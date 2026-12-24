# logger.py
#
# Logs every agent interaction to a .jsonl file.
# One JSON object per line — easy to read and search.

import json
import logging
from datetime import datetime
from config import LOG_FILE

logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)
logger.addHandler(logging.StreamHandler())


def log_interaction(
    user_input: str,
    intent: str,
    slots: dict,
    response: str,
    validation: dict | None = None,
    execution: dict | None = None,
) -> None:
    """
    Appends one interaction as a JSON line to the log file.

    Args:
        user_input: what the user typed
        intent:     what the LLM classified it as
        slots:      what the LLM extracted
        response:   the LLM's natural language reply
        validation: result from validate_slots() or None for general_chat
        execution:  result from execute_tool() or None if skipped
    """
    entry = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "user_input": user_input,
        "intent": intent,
        "slots": slots,
        "response": response,
        "validation": validation,
        "execution": execution,
    }

    log_line = json.dumps(entry)
    logger.debug(log_line)

    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(log_line + "\n")
