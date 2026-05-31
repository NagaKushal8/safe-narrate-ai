"""
Simple command-line interface for AI Storytelling Assistant
Run this to interact with the agent via terminal
"""

import sys
import io
from contextlib import redirect_stdout, redirect_stderr
import config
from main import build_graph

def main():
    """Simple CLI for the storytelling agent"""
    
    if not config.OPENAI_API_KEY:
        print("ERROR: No API key found. Set the OPENAI_API_KEY environment variable.")
        return
    
    print("Initializing AI Storytelling Assistant...")
    app = build_graph()
    print("Ready. Type 'quit' to exit.\n")
    
    while True:
        user_input = input("You: ").strip()
        if user_input.lower() in ["quit", "exit", "q"]:
            print("Goodbye!")
            break

        if not user_input:
            continue

        state = {
            "messages": [],
            "user_input": user_input,
            "intent": "",
            "story_plan": {},
            "story_draft": "",
            "judge_feedback": "",
            "revision_count": 0,
            "final_story": ""
        }
       
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                result = app.invoke(state, {"configurable": {"thread_id": "cli_session"}})
            
            response = result.get("final_story", "No response generated.")
            print(f"\nAssistant: {response}\n")
        except Exception as e:
            print(f"\nError: {e}\n")

if __name__ == "__main__":
    main()
