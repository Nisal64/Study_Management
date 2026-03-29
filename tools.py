# tools.py
#
# The EXECUTION end of the pipeline.
# Takes a structured JSON dict (intent + slots) and calls
# the correct DatabaseManager method.
#
# Right now: only supports "add_subject".
# We'll add more intents later, one at a time.


# ---------------------------------------------------------------------------
# TOOL REGISTRY
# ---------------------------------------------------------------------------
# This is just DATA — it describes what each intent needs.
# "required" = must be present or we can't execute.
# "optional" = has a default value if the user doesn't provide it.
#
# Later, the LLM output will be checked against this.
# For now, YOU provide the JSON manually to test.
# ---------------------------------------------------------------------------

TOOL_REGISTRY = {
    "add_subject": {
        "description": "Add a new study subject",
        "required": ["name", "short_code"],
        "optional": {
            "color": "#4F6D7A",       # default color if user doesn't pick one
        },
    },
}


# ---------------------------------------------------------------------------
# validate_slots(intent, slots)
# ---------------------------------------------------------------------------
# Checks the provided slots against what the intent requires.
#
# Args:
#   intent (str):  e.g. "add_subject"
#   slots  (dict): e.g. {"name": "Database Systems", "short_code": "DS"}
#
# Returns a dict with three keys:
#   "valid"   (bool):       True if all required slots are present
#   "filled"  (dict):       slots that were provided (including defaults for optional)
#   "missing" (list[str]):  names of required slots that are missing
# ---------------------------------------------------------------------------

def validate_slots(intent: str, slots: dict) -> dict:

    # Step 1: check if we even know this intent
    if intent not in TOOL_REGISTRY:
        return {
            "valid": False,
            "filled": {},
            "missing": [],
            "error": f"Unknown intent: {intent}",
        }

    tool = TOOL_REGISTRY[intent]

    # Step 2: find which required slots are missing
    missing = [slot for slot in tool["required"] if slot not in slots]

    # Step 3: build the final slots dict with defaults for optional slots
    # start with the optional defaults, then override with what the user gave
    filled = {}
    for opt_name, opt_default in tool["optional"].items():
        filled[opt_name] = slots.get(opt_name, opt_default)

    # add all the required slots that were provided
    for req_name in tool["required"]:
        if req_name in slots:
            filled[req_name] = slots[req_name]

    return {
        "valid": len(missing) == 0,
        "filled": filled,
        "missing": missing,
    }


# ---------------------------------------------------------------------------
# execute_tool(db, intent, slots)
# ---------------------------------------------------------------------------
# Actually calls the DatabaseManager method.
# Only call this AFTER validate_slots() returns valid=True.
#
# Args:
#   db     (DatabaseManager): the database instance
#   intent (str):             e.g. "add_subject"
#   slots  (dict):            the filled slots from validate_slots()
#
# Returns a dict:
#   "success" (bool):  did the DB call succeed?
#   "message" (str):   human-readable result
# ---------------------------------------------------------------------------

def execute_tool(db, intent: str, slots: dict) -> dict:

    # Step 1: validate first
    result = validate_slots(intent, slots)

    if not result["valid"]:
        return {
            "success": False,
            "message": f"Missing required fields: {result['missing']}",
        }

    filled = result["filled"]

    # Step 2: route to the correct DB method based on intent
    if intent == "add_subject":
        ok = db.add_subject(
            name=filled["name"],
            color=filled["color"],
            short_code=filled["short_code"],
        )
        if ok:
            return {
                "success": True,
                "message": f"Added subject '{filled['name']}' ({filled['short_code']})",
            }
        else:
            return {
                "success": False,
                "message": f"Database error: could not add subject '{filled['name']}'",
            }

    # if we get here, the intent is in the registry but has no handler yet
    return {
        "success": False,
        "message": f"Intent '{intent}' is registered but not implemented yet",
    }


# ---------------------------------------------------------------------------
# TEST SECTION
# ---------------------------------------------------------------------------
# Run this file directly:  python tools.py
# It creates a real DB, feeds hardcoded JSON, and prints every step.
# This is your debugger — change the test_input dict to try different cases.
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    from database import DatabaseManager

    # --- setup ---
    db = DatabaseManager()
    db.create_tables()
    db.migrate()
    db.seed_task_types()

    print("=" * 50)
    print("TOOL EXECUTION PIPELINE TEST")
    print("=" * 50)

    # ---------------------------------------------------------------
    # TEST 1: all slots provided (should succeed)
    # ---------------------------------------------------------------
    test_input = {
        "intent": "add_subject",
        "slots": {
            "name": "Database Systems",
            "short_code": "DS",
            "color": "#3498db",
        },
    }

    print(f"\n--- Test 1: All slots provided ---")
    print(f"Input: {test_input}")

    validation = validate_slots(test_input["intent"], test_input["slots"])
    print(f"Validation: {validation}")

    if validation["valid"]:
        result = execute_tool(db, test_input["intent"], test_input["slots"])
        print(f"Execution: {result}")
    else:
        print(f"Skipped execution — missing: {validation['missing']}")

    # ---------------------------------------------------------------
    # TEST 2: color missing (should still succeed — uses default)
    # ---------------------------------------------------------------
    test_input_2 = {
        "intent": "add_subject",
        "slots": {
            "name": "Linear Algebra",
            "short_code": "LA",
        },
    }

    print(f"\n--- Test 2: Color missing (should use default) ---")
    print(f"Input: {test_input_2}")

    validation_2 = validate_slots(test_input_2["intent"], test_input_2["slots"])
    print(f"Validation: {validation_2}")

    if validation_2["valid"]:
        result_2 = execute_tool(db, test_input_2["intent"], test_input_2["slots"])
        print(f"Execution: {result_2}")
    else:
        print(f"Skipped execution — missing: {validation_2['missing']}")

    # ---------------------------------------------------------------
    # TEST 3: name missing (should fail validation)
    # ---------------------------------------------------------------
    test_input_3 = {
        "intent": "add_subject",
        "slots": {
            "short_code": "XX",
        },
    }

    print(f"\n--- Test 3: Name missing (should fail) ---")
    print(f"Input: {test_input_3}")

    validation_3 = validate_slots(test_input_3["intent"], test_input_3["slots"])
    print(f"Validation: {validation_3}")

    if validation_3["valid"]:
        result_3 = execute_tool(db, test_input_3["intent"], test_input_3["slots"])
        print(f"Execution: {result_3}")
    else:
        print(f"Skipped execution — missing: {validation_3['missing']}")

    # ---------------------------------------------------------------
    # Verify: print all subjects now in the database
    # ---------------------------------------------------------------
    print(f"\n--- Subjects in DB ---")
    for s in db.get_subjects():
        print(f"  id={s['id']}  name={s['name']}  code={s['short_code']}  color={s['color']}")

    print("\n" + "=" * 50)
    print("DONE")
    print("=" * 50)
