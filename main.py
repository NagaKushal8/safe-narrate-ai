import sys
import json
import re
import ast
from openai import OpenAI
from typing import TypedDict, Literal
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
import config

# Fix Unicode encoding for Windows console
if sys.platform == 'win32':
    import os
    os.system('chcp 65001 > nul')

"""
Before submitting the assignment, describe here in a few sentences what you would have built next if you spent 2 more hours on this project:

With 2 more hours, I would:
1) Improve jailbreak resistance by refining the architecture and prompts
2) Enhance personalization by remembering prior interactions and preferences 
3) Experiment with themes, characters, and prompt variations to generate more creative and dynamic stories
"""


class StoryState(TypedDict):
    """State object for the LangGraph workflow"""
    messages: list[dict]
    user_input: str
    intent: str
    story_plan: dict
    story_draft: str
    judge_feedback: str
    revision_count: int
    final_story: str


def call_model(prompt: str, max_tokens=3000, temperature=0.7) -> str:
    """Call OpenAI API with given prompt"""
    client = OpenAI(api_key=config.OPENAI_API_KEY)
    resp = client.chat.completions.create(
        model=config.MODEL_NAME,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=max_tokens,
        temperature=temperature,
    )
    return resp.choices[0].message.content


def talking_agent(state: StoryState) -> StoryState:
    """Routes conversation and determines if story generation is needed"""
    user_input = state["user_input"]
    messages = state.get("messages", [])
    
    # Check content safety first (layered input guardrail)
    is_safe, safety_message, reason = config.check_input_safety(user_input)
    if not is_safe:
        # Reject inappropriate content
        state["intent"] = "chat"
        state["messages"].append({"role": "user", "content": user_input})
        state["messages"].append({"role": "assistant", "content": safety_message})
        state["final_story"] = safety_message
        print(f"\n  Content filter: blocked ({reason})")
        return state
    
    # Keep last N messages for context
    recent_messages = messages[-config.MEMORY_MESSAGE_LIMIT:] if len(messages) > config.MEMORY_MESSAGE_LIMIT else messages
    
    context = "\n".join([f"{m['role']}: {m['content']}" for m in recent_messages[-3:]])
    
    prompt = config.PROMPT_INTENT_CLASSIFICATION.format(
        context=context,
        user_input=user_input
    )
    
    intent = call_model(prompt, max_tokens=config.MAX_TOKENS_INTENT, temperature=config.TEMPERATURE_INTENT).strip().lower()
    
    if "story" in intent:
        state["intent"] = "story"
    else:
        state["intent"] = "chat"
    
    state["messages"].append({"role": "user", "content": user_input})
    
    print(f"\n{config.LOG_INTENT_DETECTED.format(intent=state['intent'])}")
    
    return state


def planner_agent(state: StoryState) -> StoryState:
    """Parses user request and creates structured story plan"""
    user_input = state["user_input"]
    
    prompt = config.PROMPT_STORY_PLANNER.format(
        user_input=user_input,
        default_character=config.PROFILE["character"],
        default_setting=config.PROFILE["setting"],
        default_age=config.PROFILE["age"],
        default_name=config.PROFILE["name"],
        default_length=config.PROFILE["length"]
    )
    
    plan_str = call_model(prompt, max_tokens=config.MAX_TOKENS_PLANNER, temperature=config.TEMPERATURE_PLANNER)
    
    try:
        # Remove markdown code blocks if present
        if '```json' in plan_str:
            plan_str = plan_str.split('```json')[1].split('```')[0]
        elif '```' in plan_str:
            plan_str = plan_str.split('```')[1].split('```')[0]
        
        # Find JSON object boundaries
        start = plan_str.find('{')
        end = plan_str.rfind('}')
        
        if start == -1 or end == -1 or end < start:
            raise ValueError("No valid JSON object found")
        
        # Extract and clean JSON
        json_str = plan_str[start:end + 1]
        json_str = re.sub(r'[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f]', '', json_str)
        
        # Parse JSON
        try:
            story_plan = json.loads(json_str)
        except json.JSONDecodeError:
            story_plan = ast.literal_eval(json_str)
        
        # Ensure all required fields exist with defaults
        if "character" not in story_plan:
            story_plan["character"] = config.PROFILE["character"]
        if "setting" not in story_plan:
            story_plan["setting"] = config.PROFILE["setting"]
        if "plot" not in story_plan:
            story_plan["plot"] = "goes on an exciting adventure"
        if "age" not in story_plan:
            story_plan["age"] = config.PROFILE["age"]
        if "name" not in story_plan:
            story_plan["name"] = config.PROFILE["name"]
        if "length" not in story_plan:
            story_plan["length"] = config.PROFILE["length"]
            
    except (json.JSONDecodeError, ValueError, KeyError, TypeError) as e:
        # Fallback plan if parsing fails
        print(f"   Warning: JSON parsing failed, using fallback plan")
        story_plan = {
            "character": config.PROFILE["character"],
            "setting": config.PROFILE["setting"],
            "plot": "goes on an exciting adventure and learns something valuable",
            "age": config.PROFILE["age"],
            "name": config.PROFILE["name"],
            "length": config.PROFILE["length"]
        }
    
    # Ensure story_plan is a dictionary
    if not isinstance(story_plan, dict):
        story_plan = {
            "character": config.PROFILE["character"],
            "setting": config.PROFILE["setting"],
            "plot": "goes on an exciting adventure and learns something valuable",
            "age": config.PROFILE["age"],
            "name": config.PROFILE["name"],
            "length": config.PROFILE["length"]
        }
    
    state["story_plan"] = story_plan
    print(f"\n{config.LOG_PLAN_CREATED}")
    print(f"   {json.dumps(story_plan, indent=2)}")
    
    return state


def story_generator_agent(state: StoryState) -> StoryState:
    """Generates engaging story from the plan"""
    plan = state["story_plan"]
    
    # Safety check: ensure plan is a dictionary
    if not isinstance(plan, dict):
        plan = {
            "character": config.PROFILE["character"],
            "setting": config.PROFILE["setting"],
            "plot": "goes on an exciting adventure",
            "age": config.PROFILE["age"],
            "name": config.PROFILE["name"],
            "length": config.PROFILE["length"]
        }
    
    # Use the length from the plan to determine max_tokens
    story_length = plan.get('length', config.PROFILE['length'])
    
    prompt = config.PROMPT_STORY_GENERATOR.format(
        character=plan.get('character', config.PROFILE['character']),
        setting=plan.get('setting', config.PROFILE['setting']),
        plot=plan.get('plot', 'goes on an exciting adventure'),
        age=plan.get('age', config.PROFILE['age']),
        name=plan.get('name', config.PROFILE['name']),
        length=story_length
    )
    
    # Use the length from plan as max_tokens for the API call
    story = call_model(prompt, max_tokens=story_length, temperature=config.TEMPERATURE_GENERATOR)
    state["story_draft"] = story
    
    print(f"\n{config.LOG_STORY_GENERATED.format(revision=state.get('revision_count', 0) + 1)}")
    
    return state


def judge_agent(state: StoryState) -> StoryState:
    """Evaluates story quality and alignment with plan"""
    story = state["story_draft"]
    plan = state["story_plan"]
    
    prompt = config.PROMPT_STORY_JUDGE.format(
        story_plan=json.dumps(plan, indent=2),
        story_draft=story
    )
    
    feedback = call_model(prompt, max_tokens=config.MAX_TOKENS_JUDGE, temperature=config.TEMPERATURE_JUDGE).strip()
    state["judge_feedback"] = feedback
    
    print(f"\n{config.LOG_JUDGE_FEEDBACK.format(feedback=feedback)}")
    
    return state


def should_revise(state: StoryState) -> Literal["revise", "approve"]:
    """Determines if story needs revision"""
    feedback = state["judge_feedback"]
    revision_count = state.get("revision_count", 0)
    
    # Max attempts check
    if revision_count >= config.MAX_REVISIONS - 1:
        print(f"\n{config.LOG_MAX_REVISIONS.format(max_revisions=config.MAX_REVISIONS)}")
        return "approve"
    
    if "APPROVED" in feedback.upper():
        return "approve"
    else:
        return "revise"


def revise_plan(state: StoryState) -> StoryState:
    """Modifies plan based on judge feedback"""
    plan = state["story_plan"]
    feedback = state["judge_feedback"]
    
    prompt = config.PROMPT_PLAN_REVISION.format(
        current_plan=json.dumps(plan, indent=2),
        feedback=feedback
    )
    
    plan_str = call_model(prompt, max_tokens=config.MAX_TOKENS_PLANNER, temperature=config.TEMPERATURE_PLANNER)
    
    try:
        start = plan_str.find('{')
        end = plan_str.rfind('}') + 1
        if start != -1 and end > start:
            plan_str = plan_str[start:end]
        revised_plan = json.loads(plan_str)
    except json.JSONDecodeError:
        revised_plan = plan.copy()
        revised_plan["plot"] = plan["plot"] + " with more detail"
    
    state["story_plan"] = revised_plan
    state["revision_count"] = state.get("revision_count", 0) + 1
    
    print(f"\n{config.LOG_REVISING.format(attempt=state['revision_count'] + 1, max_attempts=config.MAX_REVISIONS)}")
    
    return state


def finalize_story(state: StoryState) -> StoryState:
    """Outputs final story to user"""
    story = state["story_draft"]

    # Output guardrail: re-screen the generated story before sending it out
    is_safe, safety_message, reason = config.check_output_safety(story)
    if not is_safe:
        story = safety_message
        print(f"\n  Output filter: story blocked ({reason})")

    state["final_story"] = story
    
    print(f"\n{'='*60}")
    print(f"📚 FINAL STORY")
    print(f"{'='*60}\n")
    print(story)
    print(f"\n{'='*60}\n")
    
    state["messages"].append({"role": "assistant", "content": story})
    
    return state


def general_chat(state: StoryState) -> StoryState:
    """Handles general conversation"""
    user_input = state["user_input"]
    messages = state.get("messages", [])
    
    recent_messages = messages[-config.MEMORY_MESSAGE_LIMIT:] if len(messages) > config.MEMORY_MESSAGE_LIMIT else messages
    context = "\n".join([f"{m['role']}: {m['content']}" for m in recent_messages])
    
    # Extract user's name from context if mentioned, otherwise use default
    user_name = config.PROFILE["name"]
    for msg in recent_messages:
        content_lower = msg.get("content", "").lower()
        if "my name is" in content_lower or "i am" in content_lower or "i'm" in content_lower:
            # Try to extract name
            words = msg["content"].split()
            for i, word in enumerate(words):
                if word.lower() in ["is", "am"] and i + 1 < len(words):
                    potential_name = words[i + 1].strip(".,!?").capitalize()
                    if len(potential_name) > 1 and potential_name.isalpha():
                        user_name = potential_name
                        break
    
    prompt = config.PROMPT_GENERAL_CHAT.format(
        name=user_name,
        context=context,
        user_input=user_input
    )
    
    response = call_model(prompt, max_tokens=config.MAX_TOKENS_CHAT, temperature=config.TEMPERATURE_CHAT)

    # Output guardrail: chat replies are screened too
    is_safe, safety_message, reason = config.check_output_safety(response)
    if not is_safe:
        response = safety_message
        print(f"\n  Output filter: chat reply blocked ({reason})")

    print(f"\n{config.LOG_CHAT_RESPONSE.format(response=response)}\n")

    state["messages"].append({"role": "assistant", "content": response})
    state["final_story"] = response
    
    return state


def route_intent(state: StoryState) -> Literal["story", "chat", "end"]:
    """Routes based on detected intent"""
    # If final_story is already set (e.g., by content filter), skip to end
    if state.get("final_story"):
        return "end"
    return state["intent"]


def build_graph():
    """Constructs the LangGraph workflow"""
    workflow = StateGraph(StoryState)
    
    # Add nodes
    workflow.add_node("talking_agent", talking_agent)
    workflow.add_node("planner", planner_agent)
    workflow.add_node("generator", story_generator_agent)
    workflow.add_node("judge", judge_agent)
    workflow.add_node("revise", revise_plan)
    workflow.add_node("finalize", finalize_story)
    workflow.add_node("chat", general_chat)
    
    # Set entry point
    workflow.set_entry_point("talking_agent")
    
    # Add conditional routing from talking agent
    workflow.add_conditional_edges(
        "talking_agent",
        route_intent,
        {
            "story": "planner",
            "chat": "chat",
            "end": END
        }
    )
    
    # Story pipeline
    workflow.add_edge("planner", "generator")
    workflow.add_edge("generator", "judge")
    
    # Judge decision
    workflow.add_conditional_edges(
        "judge",
        should_revise,
        {
            "revise": "revise",
            "approve": "finalize"
        }
    )
    
    # Revision loop back to generator
    workflow.add_edge("revise", "generator")
    
    # End points
    workflow.add_edge("finalize", END)
    workflow.add_edge("chat", END)
    
    # Compile with memory
    memory = MemorySaver()
    app = workflow.compile(checkpointer=memory)
    
    return app


def main():
    """Main execution loop"""

    if not config.OPENAI_API_KEY:
        print(config.ERROR_NO_API_KEY)
        return
    
    print(config.WELCOME_MESSAGE)
    print()
    
    app = build_graph()
    thread_id = "story_session_1"
    
    while True:
        user_input = input("You: ").strip()
        
        if user_input.lower() in ["quit", "exit", "bye"]:
            print(config.GOODBYE_MESSAGE)
            break
        
        if not user_input:
            continue
        
        # Initialize state
        initial_state = {
            "messages": [],
            "user_input": user_input,
            "intent": "",
            "story_plan": {},
            "story_draft": "",
            "judge_feedback": "",
            "revision_count": 0,
            "final_story": ""
        }
        
        # Run the graph
        graph_config = {"configurable": {"thread_id": thread_id}}
        
        try:
            result = app.invoke(initial_state, graph_config)
        except Exception as e:
            print(f"\n Error: {e}")
            print("Let's try again!\n")


if __name__ == "__main__":
    main()