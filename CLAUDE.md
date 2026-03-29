# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the App

```bash
pip install -r requirements.txt
streamlit run app.py
```

To test the tool execution pipeline independently:
```bash
python tools.py
```

## Architecture

Streamlit study planner with SQLite backend and an AI natural language layer (in progress).

**File responsibilities:**
- `app.py` — All UI code. No SQL. Routes pages: Today, Schedule, Plan, Chat. Creates the single `DatabaseManager` instance in session state.
- `database.py` — ALL database operations. Single class `DatabaseManager`. No SQL exists anywhere else. Returns dicts, never raw rows.
- `tools.py` — Intent-to-function execution pipeline. `TOOL_REGISTRY` defines intents and their required/optional slots. `validate_slots()` checks completeness. `execute_tool()` routes to the correct `DatabaseManager` method.
- `agent.py` — LLM layer (in progress). Will connect user natural language → Ollama (llama3.1:8b) via LangChain → structured JSON output → `tools.py` for execution.
- `utils.py` — Pure helper functions (date formatting, urgency calculation, calendar event building). No DB or UI code.
- `config.py` — Constants only. No user data. Colors, urgency thresholds, task/event/repeat types.

**Data flow:**
```
User (Streamlit UI or Chat) → app.py → database.py → SQLite
User (Chat) → app.py → agent.py (LLM) → tools.py → database.py → SQLite
```

**Database relationships:**
```
subjects (parent)
├── tasks (CASCADE delete)
│   ├── scheduled_sessions (CASCADE delete)
│   └── timer_sessions (CASCADE delete)
├── fixed_events (SET NULL on subject delete)
task_types (standalone, has is_default flag)
```

## Coding Conventions (from `practices` file)

- Comments explain WHY, not WHAT
- Always use keyword arguments: `db.add_subject(name=..., color=..., short_code=...)`
- Type hints on every function (params and return)
- Every function gets a docstring
- No magic numbers — use `config.py`
- One function = one job
- No hardcoded strings — use constants
- SQL: always `?` placeholders, never f-strings
- DatabaseManager: context manager for every connection, `PRAGMA foreign_keys = ON` on every connection, try/except returning True/False

**Naming:** tables → `lowercase_plural_snake`, columns → `lowercase_snake`, methods → `verb_noun` (get_tasks, add_subject), constants → `UPPERCASE`

## Tools System (AI Pipeline)

`TOOL_REGISTRY` in `tools.py` maps intent names to slot definitions. When adding a new intent:
1. Add entry to `TOOL_REGISTRY` with `description`, `required` slots list, `optional` slots dict with defaults
2. Add the `elif intent == "..."` branch in `execute_tool()` to call the corresponding `DatabaseManager` method
3. The system prompt in `agent.py` auto-generates from `TOOL_REGISTRY` — no manual prompt editing needed

Currently implemented: `add_subject`. All other intents pending.
