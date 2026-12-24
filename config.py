# config.py
# Developer settings only.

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

# Fixed event types — used in fixed event forms
EVENT_TYPES = ["lecture", "class", "busy", "other"]

# Repeat types — used in fixed event forms
REPEAT_TYPES = ["once", "daily", "weekly"]

# LLM config
LLM_PROVIDER = "openai"
LLM_MODEL    = "gpt-5.4-nano"

# Maps display name → LangChain provider string
LLM_PROVIDER_MAP = {
    "OpenAI":         "openai",
    "Anthropic":      "anthropic",
    "Google":         "google_genai",
    "Groq":           "groq",
    "Ollama (local)": "ollama",
}

# Provider definitions — used in the Settings page UI
# key_label / key_placeholder: None means no API key needed (local)
LLM_PROVIDERS = {
    "OpenAI": {
        "key_label":       "OpenAI API Key",
        "key_placeholder": "sk-...",
        "models":          ["gpt-5.4-nano"],
        "env_var":         "OPENAI_API_KEY",
    },
}

# Log file
LOG_FILE = "agent_log.jsonl"