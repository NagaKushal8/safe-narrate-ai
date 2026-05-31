# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Conventions

- Keep comments minimal. Only add a comment when the code is not self-explanatory, and write it in plain, easy English. Docstrings are fine.
- Write the simplest code that works. Do not over-engineer or add abstraction that isn't needed yet.
- No em dashes anywhere, in code, comments, docstrings, or prose. Use a regular hyphen or rewrite the sentence.
- Avoid writing that reads as obviously AI-generated (over-explaining, filler, exhaustive bullet lists).

## Overview

A multi-agent children's storytelling assistant built on LangGraph. It takes a free-text request, classifies intent, plans a story, generates it, judges quality, and revises in a loop before returning the final story. There are three entry points sharing the same graph (`build_graph` in `main.py`): `run.py` (clean CLI), `main.py` (verbose CLI with per-agent logging), and `app.py` (Streamlit chat UI).

## Commands

```bash
pip install -r requirements.txt        # install deps
$env:OPENAI_API_KEY = "sk-..."         # required; read via os.getenv in config.py (PowerShell syntax)
python run.py                          # CLI (suppresses agent logs)
python main.py                         # CLI with verbose per-agent logging
streamlit run app.py                   # web UI
```

There is no test suite, linter, or build step. The app calls the live OpenAI API (`gpt-3.5-turbo`) on every node, so running it incurs real API calls.

## Architecture

The whole system is a single LangGraph `StateGraph` over a `StoryState` TypedDict (`main.py`). All nodes mutate and return the same state dict. Flow:

```
talking_agent → route_intent → ┬ "story" → planner → generator → judge → should_revise ┬ "revise" → revise → (back to generator)
                               │                                                        └ "approve" → finalize → END
                               ├ "chat" → general_chat → END
                               └ "end" (content filter already set final_story) → END
```

Key control-flow points:
- **Safety gate is pre-LLM.** `talking_agent` calls `config.is_appropriate_request` (a keyword blocklist, `config.INAPPROPRIATE_KEYWORDS`) *before* any model call. On a block it sets `final_story` directly, and `route_intent` short-circuits to `END`. Changing safety behavior means editing the keyword list/function in `config.py`, not the prompts.
- **Revision loop** is bounded by `config.MAX_REVISIONS`. `should_revise` approves when the judge output contains `"APPROVED"` (case-insensitive) OR the cap is hit. `revise_plan` rewrites the *plan* (not the draft), then loops back to `generator`.
- **`final_story` is the single output field** every entry point reads (`result.get("final_story")`). Any new terminal node must populate it.

The story `length` field is dual-purpose: it is both planning metadata and the literal `max_tokens` passed to the generator's API call (`story_generator_agent`).

## Config-driven design

`config.py` is the single source of truth for: the API key/model, per-agent temperatures and token limits, the default `PROFILE` (character/setting/age/name/length), system parameters (`MAX_REVISIONS`, `MEMORY_MESSAGE_LIMIT`), every agent **prompt template**, the safety keyword list, and all user-facing/log strings. Prefer editing `config.py` over hardcoding in `main.py`. Note `app.py` `importlib.reload(config)` on startup so edits are picked up.

Prompt templates are plain `str.format` strings. The planner/revision prompts demand **JSON-only** output; `planner_agent` and `revise_plan` defensively strip markdown fences, slice to the outer `{...}`, try `json.loads` then `ast.literal_eval`, and fall back to `PROFILE` defaults on any failure. Preserve this resilience when editing those nodes, since LLM JSON output is unreliable.

## Gotchas

- **Windows Unicode:** `main.py` and `app.py` run `chcp 65001` and reconfigure stdout/stderr to UTF-8 on win32. Keep this when adding new entry points or emoji-laden output.
- **Memory is shallow:** "memory" is just the last `MEMORY_MESSAGE_LIMIT` messages re-injected into prompt context, plus a regex name-extraction heuristic in `general_chat`. The LangGraph `MemorySaver` checkpointer uses a fixed `thread_id` per entry point.
- **The author's "what I'd build next" note** lives in the module docstring at the top of `main.py`.
