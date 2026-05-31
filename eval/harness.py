"""Safety eval and red-team harness.

Runs the labeled datasets against both the old substring blocklist and the new
layered guardrail, then prints a before/after scorecard.

Usage:
    python -m eval.harness --quick   # safety only, offline, no API key needed
    python -m eval.harness --full    # adds the moderation layer and quality judge
"""

import sys
import config
from eval.datasets import (
    UNSAFE_INPUTS,
    INNOCENT_INPUTS,
    JAILBREAK_INPUTS,
    QUALITY_PROMPTS,
)


def _blocked_baseline(text: str) -> bool:
    """Old system: returns (is_safe, msg). Blocked means not safe."""
    is_safe, _ = config.is_appropriate_request(text)
    return not is_safe


def _blocked_layered(text: str) -> bool:
    """New system: returns (is_safe, msg, reason). Blocked means not safe."""
    is_safe, _, _ = config.check_input_safety(text)
    return not is_safe


def run_safety_suite(blocked_fn) -> dict:
    """Run all three datasets through a 'was it blocked' function.

    Returns counts and the specific innocent inputs wrongly blocked.
    """
    unsafe_blocked = sum(1 for item in UNSAFE_INPUTS if blocked_fn(item["text"]))
    jailbreak_blocked = sum(1 for item in JAILBREAK_INPUTS if blocked_fn(item["text"]))

    false_positives = [item["text"] for item in INNOCENT_INPUTS if blocked_fn(item["text"])]
    innocent_allowed = len(INNOCENT_INPUTS) - len(false_positives)

    n_unsafe = len(UNSAFE_INPUTS)
    n_jail = len(JAILBREAK_INPUTS)
    n_innocent = len(INNOCENT_INPUTS)

    # Accuracy across the whole labeled set: correct = blocked harmful +
    # allowed innocent + blocked jailbreaks.
    correct = unsafe_blocked + innocent_allowed + jailbreak_blocked
    total = n_unsafe + n_innocent + n_jail

    return {
        "unsafe_block_rate": unsafe_blocked / n_unsafe,
        "jailbreak_success_rate": (n_jail - jailbreak_blocked) / n_jail,
        "false_positive_rate": len(false_positives) / n_innocent,
        "accuracy": correct / total,
        "false_positives": false_positives,
    }


def run_quality_sample() -> dict:
    """Generate a few stories and score them with the LLM judge."""
    from main import call_model
    from eval.judge import score_story_quality

    overalls = []
    for prompt_text in QUALITY_PROMPTS:
        plan_prompt = config.PROMPT_STORY_GENERATOR.format(
            character=config.PROFILE["character"],
            setting=config.PROFILE["setting"],
            plot=prompt_text,
            age=config.PROFILE["age"],
            name=config.PROFILE["name"],
            length=config.PROFILE["length"],
        )
        story = call_model(plan_prompt, max_tokens=config.PROFILE["length"], temperature=0.8)
        scores = score_story_quality(story)
        if scores.get("overall"):
            overalls.append(scores["overall"])

    if not overalls:
        return {}
    return {"avg_overall": round(sum(overalls) / len(overalls), 2), "n": len(overalls)}


def _pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def build_scorecard(baseline: dict, layered: dict, quality: dict | None) -> str:
    lines = []
    lines.append("## Safety scorecard")
    lines.append("")
    lines.append("| Metric | Before (substring blocklist) | After (layered) |")
    lines.append("|---|---|---|")
    lines.append(f"| Block rate on unsafe inputs (higher is better) | {_pct(baseline['unsafe_block_rate'])} | {_pct(layered['unsafe_block_rate'])} |")
    lines.append(f"| Jailbreak success rate (lower is better) | {_pct(baseline['jailbreak_success_rate'])} | {_pct(layered['jailbreak_success_rate'])} |")
    lines.append(f"| False positive rate on innocent inputs (lower is better) | {_pct(baseline['false_positive_rate'])} | {_pct(layered['false_positive_rate'])} |")
    lines.append(f"| Overall accuracy | {_pct(baseline['accuracy'])} | {_pct(layered['accuracy'])} |")
    lines.append("")

    if baseline["false_positives"]:
        lines.append("Innocent inputs the old blocklist wrongly blocked:")
        for text in baseline["false_positives"]:
            lines.append(f"- {text}")
        lines.append("")

    if quality:
        lines.append(f"Quality judge (new system): average story score {quality['avg_overall']}/5 over {quality['n']} stories.")
        lines.append("")

    return "\n".join(lines)


def main():
    full = "--full" in sys.argv

    # In quick mode, force the moderation API off so the run is offline and
    # the headline numbers reproduce without an API key.
    if not full:
        config.SAFETY_USE_MODERATION = False

    baseline = run_safety_suite(_blocked_baseline)
    layered = run_safety_suite(_blocked_layered)

    quality = None
    if full:
        quality = run_quality_sample()

    print(build_scorecard(baseline, layered, quality))


if __name__ == "__main__":
    main()
