# config.py
# Developer settings only.
# User data NEVER goes here — that belongs in the database.

APP_NAME = "Study Planner"
APP_ICON = "📚"

# Database filename
DB_NAME = "study_planner.db"

# Colour palette
COLORS = {
    "dark":       "#2D2A26",
    "background": "#F8F7F4",
    "muted":      "#8A8680",
    "border":     "#E8E5E0",
    "success":    "#7FBF7F",
    "danger":     "#C06C84",
    "warning":    "#C0956C",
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