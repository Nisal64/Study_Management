# config.py
# Developer settings only.
# User data NEVER goes here — that belongs in the database.

APP_NAME = "Study Planner"
APP_ICON = "📚"

# Database filename
DB_NAME = "study_planner.db"

# Colour FOR utils.py
COLORS = {
    "dark":       "#0F172A",
    "background": "#F8FAFC",
    "muted":      "#64748B",
    "border":     "#E2E8F0",
    "success":    "#059669",
    "danger":     "#DC2626",
    "warning":    "#D97706",
    "accent":     "#4F46E5",
    "accent_bg":  "#EEF2FF",
}

# Urgency thresholds in days
# used by get_urgency() in utils.py
URGENCY = {
    "high":   3,    # red   — due very soon
    "medium": 7,    # orange — due this week
    "low":    14,   # purple — due this fortnight
}

# Task types — used in forms and filters
TASK_TYPES = ["assignment", "exam"]

# Fixed event types — used in fixed event forms
EVENT_TYPES = ["lecture", "class", "busy", "other"]

# Repeat types — used in fixed event forms
REPEAT_TYPES = ["once", "daily", "weekly"]

# LLM config
# Switch models by changing only these two lines.
# Providers: "ollama" | "openai" | "anthropic" | "google_genai" | "groq"
# API keys must be set as environment variables — not here.
#   openai      → OPENAI_API_KEY
#   anthropic   → ANTHROPIC_API_KEY
#   google_genai→ GOOGLE_API_KEY
#   groq        → GROQ_API_KEY
#   ollama      → no key needed
LLM_PROVIDER = "openai"
LLM_MODEL    = "gpt-5.4"

# Log file
LOG_FILE = "agent_log.jsonl"