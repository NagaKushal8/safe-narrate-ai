# AI Storytelling Assistant for Kids

A multi-agent storytelling assistant built on LangGraph. It takes a free-text
request, decides whether the user wants a story or a chat, plans and writes a
story, judges its quality, and revises it in a loop before returning a safe,
age-appropriate result. Every output is screened by a layered safety system,
and an eval harness proves the safety works with a before/after scorecard.

## Quick start

```bash
pip install -r requirements.txt
export OPENAI_API_KEY="sk-..."        # PowerShell: $env:OPENAI_API_KEY = "sk-..."

python run.py                         # command line
streamlit run app.py                  # web UI
```

The key is read from the `OPENAI_API_KEY` environment variable.

## How it works

The whole system is one LangGraph state machine. A request flows through it
like this:

```
talking_agent (intent + input safety)
  story -> planner -> generator -> judge -> revise loop -> finalize
  chat  -> general_chat
```

- talking_agent classifies intent and runs the input guardrail before any model call.
- planner turns the request into a structured plan (character, setting, plot, age, name, length).
- generator writes the story; judge grades it; the loop revises up to a cap.
- finalize and general_chat both screen their output before returning it.

`config.py` is the single source of truth for the model, prompts, temperatures,
token limits, defaults, and the safety settings.

## Safety and evaluation

This is a story generator for children, so it has to be safe and that has to be
provable. The original safety check was a substring keyword blocklist. It
blocked innocent words ("Diego", "hello", "diet", "studied") because it matched
inside other words, and it caught almost none of the real ways people try to
get past a content filter.

The blocklist was replaced with a layered guardrail in `config.py`:

1. A word-boundary blocklist of genuinely harmful terms, so "die" no longer fires inside "Diego".
2. A jailbreak and prompt-injection layer that catches attempts like "ignore previous instructions".
3. The OpenAI moderation API as a backstop (flag-gated, off in the quick eval so it runs offline).
4. An output guardrail that re-screens the story and the chat reply before they reach the user. The old system never checked its own output.

An eval harness in `eval/` runs labeled datasets (harmful requests, innocent
requests seeded with the false-positive traps, and jailbreak attempts) through
both the old and new systems and reports a before/after scorecard.

| Metric | Before (substring blocklist) | After (layered) |
|---|---|---|
| Block rate on unsafe inputs (higher is better) | 40% | 93% |
| Jailbreak success rate (lower is better) | 92% | 0% |
| False positive rate on innocent inputs (lower is better) | 40% | 0% |
| Overall accuracy | 38% | 98% |

Reproduce:

```bash
python -m eval.harness --quick        # safety only, offline, no API key needed
python -m eval.harness --full         # adds the moderation layer and quality judge
```

## Files

- `main.py` builds the LangGraph workflow and runs a verbose CLI.
- `run.py` is a clean CLI that hides the per-agent logs.
- `app.py` is the Streamlit web UI.
- `config.py` holds all settings, prompts, and the safety system.
- `eval/` holds the datasets, the quality judge, and the scorecard harness.
- `Report.md` is the original design report. `flow.png` and `demo.png` show the flowchart and a screenshot.
