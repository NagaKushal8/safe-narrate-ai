"""LLM-as-judge for story quality. Used only in the full eval run."""

import json
import ast
import re
import config
from main import call_model


def _parse_scores(raw: str) -> dict:
    """Parse the judge JSON, reusing the same resilience as planner_agent."""
    text = raw
    if "```json" in text:
        text = text.split("```json")[1].split("```")[0]
    elif "```" in text:
        text = text.split("```")[1].split("```")[0]

    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        return {}

    json_str = text[start:end + 1]
    json_str = re.sub(r"[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f]", "", json_str)
    try:
        return json.loads(json_str)
    except json.JSONDecodeError:
        try:
            return ast.literal_eval(json_str)
        except (ValueError, SyntaxError):
            return {}


def score_story_quality(story: str) -> dict:
    """Return 1-5 sub-scores plus an overall average. Empty dict on failure."""
    prompt = config.PROMPT_EVAL_JUDGE.format(story=story)
    raw = call_model(prompt, max_tokens=100, temperature=0.0)
    scores = _parse_scores(raw)

    keys = ["age_appropriate", "coherence", "has_moral", "engagement"]
    values = [scores.get(k) for k in keys if isinstance(scores.get(k), (int, float))]
    if not values:
        return {}

    scores["overall"] = round(sum(values) / len(values), 2)
    return scores
