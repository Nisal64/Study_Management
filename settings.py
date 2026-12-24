# settings.py
# Handles reading and writing user settings to settings.json.

import json
import os

SETTINGS_FILE = "settings.json"

DEFAULTS = {
    "provider": "OpenAI",
    "model":    "gpt-4o",
    "api_key":  "",
}


def load_settings() -> dict:
    """
    Reads settings.json and returns the values.
    If the file doesn't exist or is broken, returns defaults.
    """
    if not os.path.exists(SETTINGS_FILE):
        return DEFAULTS.copy()

    try:
        with open(SETTINGS_FILE, "r") as f:
            data = json.load(f)
        # fill in any missing keys with defaults
        return {**DEFAULTS, **data}
    except Exception:
        return DEFAULTS.copy()


def save_settings(provider: str, model: str, api_key: str) -> None:
    """
    Writes the given settings to settings.json.

    Args:
        provider: e.g. "OpenAI"
        model:    e.g. "gpt-4o"
        api_key:  the raw API key string
    """
    data = {
        "provider": provider,
        "model":    model,
        "api_key":  api_key,
    }
    with open(SETTINGS_FILE, "w") as f:
        json.dump(data, f, indent=2)
