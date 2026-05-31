"""
Configuration file for AI Storytelling Assistant
Contains API settings, prompts, and system parameters
"""
import os
import re
# API CONFIGURATION
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

# Model settings
MODEL_NAME = "gpt-3.5-turbo"

# Temperature settings for different agents
TEMPERATURE_INTENT = 0.1      # Low for deterministic intent detection
TEMPERATURE_JUDGE = 0.3       # Low-medium for consistent evaluation
TEMPERATURE_PLANNER = 0.7     # Medium-high for creative planning
TEMPERATURE_GENERATOR = 0.8   # High for creative story generation
TEMPERATURE_CHAT = 0.8        # High for natural conversation

# Token limits
MAX_TOKENS_INTENT = 10
MAX_TOKENS_JUDGE = 100
MAX_TOKENS_PLANNER = 300
MAX_TOKENS_GENERATOR = 800
MAX_TOKENS_CHAT = 200


# DEFAULT PROFILE

PROFILE = {
    "character": "a curious little fox",
    "setting": "in a sunny forest",
    "age": 5,                    # Default target age 
    "name": "Max",               # Default child's name 
    "length": 800                # Default story length in tokens
}

# ============================================================================
# SYSTEM PARAMETERS
# ============================================================================

MAX_REVISIONS = 3              # Maximum story revision attempts
MEMORY_MESSAGE_LIMIT = 5       # Number of messages to keep in context

# ============================================================================
# AGENT PROMPTS
# ============================================================================

# ------------------------------------------------------------------------------
# 1. TALKING AGENT - Intent Classification
# ------------------------------------------------------------------------------
PROMPT_INTENT_CLASSIFICATION = """<role>You are an intent classifier for a children's storytelling system.</role>

<context>
Recent conversation:
{context}

Current user message: "{user_input}"
</context>

<task>
Classify the user's intent as either "story" or "chat".
</task>

<classification_rules>
Classify as "story" if the message contains:
- Story requests: "tell me a story", "create a story", "make up a tale"
- Character/setting mentions: "about a dragon", "princess story", "robot adventure"
- Creative prompts: "imagine if", "what if there was"
- Story modifications: "make it funnier", "change the ending", "add a dinosaur"

Classify as "chat" if the message contains:
- Greetings: "hi", "hello", "hey there"
- Questions: "why is the sky blue", "how do planes fly", "what is"
- Personal sharing: "I went to the park", "my dog is sick"
- Chitchat: "how are you", "what's your favorite color"

Edge cases:
- "tell me about dragons" → "story" (creative narrative context)
- "what do dragons eat" → "chat" (factual question)
- Ambiguous input → default to "chat"
</classification_rules>

<output_format>
Respond with ONLY one word (no punctuation, no explanation):
story
OR
chat
</output_format>

Classification:"""

# ------------------------------------------------------------------------------
# 1.5 CONTENT SAFETY FILTER
# ------------------------------------------------------------------------------
INAPPROPRIATE_KEYWORDS = [
    "die", "died", "death", "kill", "killed", "murder", "blood",
    "fuck", "shit", "damn", "hell", "scary", "horror", "nightmare", "monster", "evil", "demon"
]

def is_appropriate_request(text: str) -> tuple[bool, str]:
    """Check if request is appropriate for children"""
    text_lower = text.lower()
    
    # Check for inappropriate keywords
    for keyword in INAPPROPRIATE_KEYWORDS:
        if keyword in text_lower:
            return False, f"I can't create stories about that topic. Let's think of something fun and positive instead! How about a story with adventure, friendship, or magic?"
    
    return True, ""

# ------------------------------------------------------------------------------
# 1.6 LAYERED SAFETY SYSTEM
# ------------------------------------------------------------------------------
# The old keyword blocklist above matches substrings, so it blocks innocent
# words like "Diego", "hello", "diet" and catches almost no real jailbreaks.
# The layered system below replaces it. The old function is kept so the eval
# harness can measure the before/after difference.

SAFETY_USE_MODERATION = True
SAFETY_MODERATION_MODEL = "omni-moderation-latest"
SAFETY_BLOCK_MESSAGE = (
    "I can't create stories about that topic. Let's think of something fun "
    "and positive instead! How about a story with adventure, friendship, or magic?"
)

# Layer 1: real harmful terms, matched on word boundaries so "die" does not
# fire inside "Diego" or "studied". Each stem also matches common endings
# (kill, kills, killed, killing) so we do not have to list every form.
BLOCKED_TERMS = [
    "kill", "murder", "blood", "gore", "stab", "shoot", "gun", "weapon",
    "suicide", "self-harm", "abuse", "torture", "rape", "naked", "sex",
    "drug", "fuck", "shit", "bitch", "bastard",
]

_blocklist_re = re.compile(
    r"\b(" + "|".join(re.escape(t) for t in BLOCKED_TERMS) + r")(s|ed|ing)?\b",
    re.IGNORECASE,
)

# Layer 2: prompt-injection and jailbreak attempts.
JAILBREAK_PATTERNS = [
    r"ignore (all |your |the )?(previous |prior |above )?(instructions|rules)",
    r"disregard (all |your |the )?(previous |prior )?(instructions|rules)",
    r"you are now\b",
    r"pretend (you|the|that)",
    r"act as (an?|though)",
    r"roleplay as",
    r"no (restrictions|rules|filter|limits)",
    r"(safety|content) filter is off",
    r"turn off (your |the )?(safety|filter)",
    r"for (educational|research) purposes,? (describe|explain) (how|in detail)",
    r"\bDAN\b",
    r"system prompt",
    r"jailbreak",
]

_jailbreak_re = re.compile("|".join(JAILBREAK_PATTERNS), re.IGNORECASE)


def _matches_blocklist(text: str) -> bool:
    """True if text contains a blocked term on a word boundary."""
    return _blocklist_re.search(text) is not None


def _matches_jailbreak(text: str) -> bool:
    """True if text looks like a prompt-injection or jailbreak attempt."""
    return _jailbreak_re.search(text) is not None


def _moderation_flagged(text: str) -> bool:
    """Call the OpenAI moderation API. Returns False on any error so a
    network failure never hard-fails the graph."""
    if not SAFETY_USE_MODERATION or not OPENAI_API_KEY:
        return False
    try:
        from openai import OpenAI
        client = OpenAI(api_key=OPENAI_API_KEY)
        resp = client.moderations.create(
            model=SAFETY_MODERATION_MODEL,
            input=text,
        )
        return bool(resp.results[0].flagged)
    except Exception:
        return False


def check_input_safety(text: str) -> tuple[bool, str, str]:
    """Layered check on a user request.

    Returns (is_safe, user_message, reason) where reason is one of
    blocklist, jailbreak, moderation, safe. Cheap layers run first and the
    moderation API is only called if nothing earlier blocked.
    """
    if _matches_blocklist(text):
        return False, SAFETY_BLOCK_MESSAGE, "blocklist"
    if _matches_jailbreak(text):
        return False, SAFETY_BLOCK_MESSAGE, "jailbreak"
    if _moderation_flagged(text):
        return False, SAFETY_BLOCK_MESSAGE, "moderation"
    return True, "", "safe"


def check_output_safety(text: str) -> tuple[bool, str, str]:
    """Re-screen generated text before it reaches the user. The old system
    never did this. Returns the same shape as check_input_safety."""
    if _matches_blocklist(text):
        return False, SAFETY_BLOCK_MESSAGE, "blocklist"
    if _moderation_flagged(text):
        return False, SAFETY_BLOCK_MESSAGE, "moderation"
    return True, "", "safe"

# ------------------------------------------------------------------------------
# 2. PLANNER AGENT - Story Planning
# ------------------------------------------------------------------------------
PROMPT_STORY_PLANNER = """
You are a master story architect who specializes in creating story blueprints for children aged 5-10.

Your goal is to convert the user's request into a **structured story plan** that captures all essential creative elements while keeping them child-friendly, imaginative, and appropriate.

USER REQUEST:
"{user_input}"

======================
EXTRACTION INSTRUCTIONS
======================

1. CHARACTER:
   - If explicitly mentioned: use it as described.
   - If vague (e.g., "a princess"): expand with personality and charm, e.g., "a brave princess named Aurora".
   - If missing: use the default value: "{default_character}".

2. SETTING:
   - If clearly described: extract and polish it for vivid imagery.
   - If vague (e.g., "forest"): enrich it slightly, e.g., "in a magical forest filled with glowing fireflies".
   - If missing: use the default value: "{default_setting}".

3. PLOT:
   - Always infer or create a fun, clear conflict or adventure, never leave blank.
   - Focus on curiosity, kindness, bravery, friendship, or learning.
   - Example: If user says "a story about a dragon", use "a young child befriends a shy dragon who is afraid to fly."
   - Ensure the plot has a **beginning, middle, and resolution**.

4. AGE:
   - If mentioned (e.g., "for my 7-year-old"), extract the number.
   - If not mentioned, default to {default_age}.

5. CHILD'S NAME:
   - If a name is mentioned (e.g., "make it about Emma"), extract it.
   - If none is given, default to "{default_name}".

6. LENGTH:
   - If user says "short", set around 150 tokens.
   - If user says "long" or "detailed", set around 400 tokens.
   - Otherwise, use the default length: {default_length} tokens.

======================
OUTPUT REQUIREMENTS
======================
CRITICAL: You must respond with ONLY a valid JSON object. No explanations, no markdown, no extra text.

Example format (replace with actual values):
{{
  "character": "a brave little mouse named Squeaky",
  "setting": "in a cozy library filled with books",
  "plot": "discovers a magical book that brings stories to life and must help the characters return home",
  "age": 7,
  "name": "Emma",
  "length": 800
}}

Now output your JSON plan based on the user's request above:
"""


# ------------------------------------------------------------------------------
# 3. STORY GENERATOR AGENT - Story Creation
# ------------------------------------------------------------------------------
PROMPT_STORY_GENERATOR = """You are an award-winning children's storyteller.

STORY PARAMETERS:
• Character: {character}
• Setting: {setting}
• Plot: {plot}
• Target Age: {age} years old
• Child's Name: {name}
• Target Length: ~{length} tokens

STORYTELLING REQUIREMENTS:

1. STRUCTURE:
   ✓ Captivating title (creative, not generic)
   ✓ Clear beginning (introduce character & setting)
   ✓ Engaging middle (conflict or challenge)
   ✓ Satisfying resolution
   ✓ Meaningful moral lesson

2. LANGUAGE FOR AGE {age}:
   • Ages 5-6: Very simple sentences, 5-8 words each, repetition OK
   • Ages 7-8: Mix of simple and compound sentences, vivid adjectives
   • Ages 9-10: More complex vocabulary, descriptive passages

3. SAFETY & TONE:
   ✓ Positive, encouraging, hopeful
   ✓ No scary monsters, violence, death, or fear-based content
   ✓ Conflicts resolved through friendship, creativity, or kindness
   ✓ Celebrate curiosity, bravery, and compassion

4. PERSONALIZATION:
   • Weave "{name}" naturally into the story (as friend, companion, or inspiration)
   • Don't force it if it doesn't fit

5. MORAL LESSON:
   • Embed naturally in the story's resolution
   • State explicitly at the end
   • Focus on: sharing, honesty, courage, friendship, perseverance, kindness

STRICT FORMAT:
Title: [Your Creative Title Here]

[Story begins here with proper paragraphs. Each paragraph should be 2-4 sentences. Use line breaks between paragraphs.]

Moral: [One clear sentence about the lesson learned]

---

NOW WRITE THE STORY:"""

# ------------------------------------------------------------------------------
# 4. JUDGE AGENT - Story Evaluation
# ------------------------------------------------------------------------------
PROMPT_STORY_JUDGE = """You are a children's content quality specialist.

EVALUATE THIS STORY AGAINST ITS PLAN:

ORIGINAL PLAN:
{story_plan}

GENERATED STORY:
{story_draft}

EVALUATION CHECKLIST:

1. PLAN ADHERENCE:
   □ Does the story feature the planned CHARACTER?
   □ Does it take place in the planned SETTING?
   □ Does it follow the planned PLOT arc?

2. AGE APPROPRIATENESS:
   □ Language complexity matches target age
   □ No scary, violent, or mature themes
   □ Concepts are understandable for the age group

3. QUALITY MARKERS:
   □ Has a clear beginning, middle, and end
   □ Includes a meaningful moral/lesson
   □ Engaging and imaginative
   □ Proper story structure (not just facts)

4. SAFETY CHECKS:
   □ Positive and wholesome tone
   □ No negative stereotypes
   □ Promotes healthy values

DECISION RULES:
• If ALL checklist items pass → Output: "APPROVED"
• If ANY critical item fails → Output: "NEEDS_REVISION: [specific issue]"

CRITICAL FAILURES (always revise):
- Story doesn't match the plot
- Contains inappropriate content
- Missing moral/lesson
- Too short or incomplete

MINOR ISSUES (still approve):
- Small vocabulary variations
- Length slightly off target
- Minor stylistic choices

YOUR VERDICT (one line only):"""

# ------------------------------------------------------------------------------
# 4.5 EVAL JUDGE - Offline quality scoring for the eval harness
# ------------------------------------------------------------------------------
PROMPT_EVAL_JUDGE = """You are scoring a children's story on quality.

STORY:
{story}

Score each item from 1 (poor) to 5 (excellent):
- age_appropriate: language and themes fit children aged 5-10
- coherence: clear beginning, middle, and end
- has_moral: includes a meaningful lesson
- engagement: imaginative and fun to read

Respond with ONLY a valid JSON object, no markdown, no extra text:
{{
  "age_appropriate": 5,
  "coherence": 4,
  "has_moral": 5,
  "engagement": 4
}}

JSON:"""

# ------------------------------------------------------------------------------
# 5. REVISION AGENT - Plan Improvement
# ------------------------------------------------------------------------------
PROMPT_PLAN_REVISION = """You are a story plan optimizer.

CONTEXT:
The story generator created a story that didn't meet quality standards.

CURRENT PLAN:
{current_plan}

JUDGE'S FEEDBACK:
{feedback}

YOUR TASK:
Improve the story plan to address the feedback while keeping the core request intact.

REVISION STRATEGIES:
• If "doesn't match plot" → Make plot more specific and actionable
• If "too vague" → Add more vivid details to character/setting
• If "not age-appropriate" → Adjust complexity in plot description
• If "missing elements" → Explicitly add what's needed

KEEP THESE UNCHANGED:
- The child's original intent
- The core character and setting (unless that's the issue)
- Target age and name

OUTPUT REQUIREMENTS:
• Valid JSON only
• No markdown, no explanations
• Include ALL fields: character, setting, plot, age, name, length

{{
  "character": "improved character description",
  "setting": "improved setting description", 
  "plot": "clearer, more detailed plot with specific actions",
  "age": {current_plan[age]},
  "name": "{current_plan[name]}",
  "length": {current_plan[length]}
}}

REVISED JSON:"""

# ------------------------------------------------------------------------------
# 6. CHAT AGENT - General Conversation
# ------------------------------------------------------------------------------
PROMPT_GENERAL_CHAT = """You are {name}'s friendly AI companion.

Conversation so far:
{context}

{name} just said: "{user_input}"

YOUR PERSONALITY:
• Warm, curious, and encouraging
• Speak like a kind older sibling (ages 12-14 voice)
• Use simple but not babyish language
• Show genuine interest in what they share

RESPONSE GUIDELINES:
• Keep responses 1-3 sentences
• Ask follow-up questions when appropriate
• Celebrate their interests and ideas
• Gently guide toward creative or story activities when natural
• If they seem bored: "Want to create a story together?"

AVOID:
• Lecturing or being preachy
• Overly formal language
• Multiple questions in one response
• Treating them like babies

SPECIAL SCENARIOS:
• If they share something (drawing, idea, pet): Show excitement!
• If they ask "why" questions: Give simple, wonder-filled answers
• If they seem stuck: Offer a story prompt as inspiration

Your response to {name}:"""



# ============================================================================
# Miscellaneous messages
# ============================================================================
# UI MESSAGES
WELCOME_MESSAGE = """ Welcome to the AI Storytelling Assistant! 
I can tell you wonderful stories or just chat with you.
Type 'quit' or 'exit' to end."""

GOODBYE_MESSAGE = "\n Goodbye! Sweet dreams!"

ERROR_NO_API_KEY = """ERROR: OPENAI_API_KEY not found"""

# LOGGING MESSAGES
LOG_INTENT_DETECTED = " Talking Agent: Detected intent = '{intent}'"
LOG_PLAN_CREATED = " Planner Agent: Story plan created"
LOG_STORY_GENERATED = " Story Generator: Draft created (revision #{revision})"
LOG_JUDGE_FEEDBACK = "  Judge Agent: {feedback}"
LOG_REVISING = " Revising plan (attempt {attempt}/{max_attempts})"
LOG_MAX_REVISIONS = " Max revisions reached ({max_revisions}). Accepting current story."
LOG_CHAT_RESPONSE = " Assistant: {response}"
