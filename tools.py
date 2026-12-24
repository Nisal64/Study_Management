# tools.py
#
# The EXECUTION end of the pipeline.
# Takes a structured JSON dict (intent + slots) and calls
# the correct DatabaseManager method.
#

# 
# TOOL REGISTRY
# 
# This is just DATA — it describes what each intent needs.
# "required" = must be present or we can't execute.
# "optional" = has a default value if the user doesn't provide it.
#
# Later, the LLM output will be checked against this.
# For now, provide the JSON manually to test.
# 

TOOL_REGISTRY = {
    "add_subject": {
        "description": "Add a new study subject",
        "required": {
            "name":       "full subject name e.g. 'Linear Algebra'",
            "short_code": "uppercase abbreviation e.g. 'LA'. Always derive from the subject name and fill with a appropriate short code not provided.",
        },
        "optional": {
            "color": {
                "default":     "#4F6D7A",
                "description": "hex color string e.g. '#3498db'. Use default if user doesn't specify.",
            },
        },
    },
    "add_task": {
        "description": "Add a new task to an existing subject.",
        "required": {
            "title":          "the task name as a string",
            "subject_name":   "the subject name as the user mentioned it e.g. 'Linear Algebra'. Be forgiving with typos and case differences.",
            "deadline":       "date in YYYY-MM-DD format e.g. '2026-05-01'. Infer the year from context if not provided.",
            "scheduled_days": "comma-separated day abbreviations e.g. 'Mon,Wed,Fri'. Use Mon,Tue,Wed,Thu,Fri,Sat,Sun only.",
            "scheduled_time": "time in HH:MM 24-hour format e.g. '14:00'",
            "daily_minutes":  "number of minutes as an integer e.g. 60",
        },
        "optional": {},
    },
    "add_quick_task": {
        "description": "Add a quick task with just a title and subject. Use this when the user wants to quickly note a task without scheduling details.",
        "required": {
            "title":        "the task name as a string",
            "subject_name": "the subject name as the user mentioned it e.g. 'Linear Algebra'. Be forgiving with typos and case differences.",
        },
        "optional": {},
    },
    "edit_task": {
        "description": "Edit an existing task. Only provide the fields the user wants to change.",
        "required": {
            "title":        "the current task title to identify which task to edit",
            "subject_name": "the subject the task belongs to. Be forgiving with typos and case differences.",
        },
        "optional": {
            "new_title": {
                "default": None,
                "description": "new title if the user wants to rename the task",
            },
            "new_subject_name": {
                "default": None,
                "description": "new subject name if the user wants to move the task to a different subject",
            },
            "deadline": {
                "default": None,
                "description": "new deadline in YYYY-MM-DD format e.g. '2026-05-01',if the user wants to change it",
            },
            "scheduled_days": {
                "default": None,
                "description": "new scheduled days as comma-separated abbreviations e.g. 'Mon,Wed,Fri'. if the user wants to change them.Use Mon,Tue,Wed,Thu,Fri,Sat,Sun only.",
            },
            "scheduled_time": {
                "default": None,
                "description": "new scheduled time in HH:MM 24-hour format e.g. '14:00'.if the user wants to change it",
            },
            "daily_minutes": {
                "default": None,
                "description": "new daily study duration as an integer number of minutes. If the user wants to change it e.g. 60",
            },
        },
    },
    "delete_subject": {
        "description": "Delete an existing subject and all its tasks.",
        "required": {
            "subject_name": "the subject name as the user mentioned it e.g. 'Linear Algebra'. Be forgiving with typos and case differences.",
        },
        "optional": {},
    },
    "delete_task": {
        "description": "Delete an existing task (regular or quick) by title and subject.",
        "required": {
            "title":        "the task title as the user mentioned it",
            "subject_name": "the subject name as the user mentioned it. Be forgiving with typos and case differences.",
        },
        "optional": {},
    },
    "edit_fixed_event": {
        "description": "Edit an existing fixed event. Only provide the fields the user wants to change.",
        "required": {
            "title": "the current event title to identify which event to edit e.g. 'Database Lecture'",
        },
        "optional": {
            "new_title": {
                "default": None,
                "description": "new title if the user wants to rename the event",
            },
            "start_date": {
                "default": None,
                "description": "new start date in YYYY-MM-DD format. e.g. '2026-04-07'.if the user wants to",
            },
            "start_time": {
                "default": None,
                "description": "new start time in HH:MM 24-hour format e.g. '09:00'.if the user wants to",
            },
            "duration_mins": {
                "default": None,
                "description": "new duration as an integer number of minutes e.g. 90.if the user wants to",
            },
            "repeat_type": {
                "default": None,
                "description": "new repeat type: one of 'once', 'daily', 'weekly'.if the user wants to",
            },
            "repeat_days": {
                "default": None,
                "description": "new repeat days as comma-separated abbreviations e.g. 'Mon,Wed,Fri'. Only for weekly events..if the user wants to",
            },
            "event_type": {
                "default": None,
                "description": "new event type: one of 'lecture', 'class', 'busy', 'other'.if the user wants to",
            },
            "end_date": {
                "default": None,
                "description": "new end date in YYYY-MM-DD format, or null to remove it.if the user wants to",
            },
            "subject_name": {
                "default": None,
                "description": "new subject name to link this event to, or null to unlink.if the user wants to",
            },
        },
    },
    "delete_fixed_event": {
        "description": "Delete an existing fixed event by title.",
        "required": {
            "title": "the event title as the user mentioned it e.g. 'Database Lecture'. Be forgiving with typos and case differences.",
        },
        "optional": {},
    },
    "add_fixed_event": {
        "description": "Add a fixed recurring or one-time event like a lecture, class, or busy block.",
        "required": {
            "title":         "the event name as a string e.g. 'Database Lecture'",
            "start_date":    "date in YYYY-MM-DD format e.g. '2026-04-07'. Infer year from context if not provided.",
            "start_time":    "time in HH:MM 24-hour format e.g. '09:00'",
            "duration_mins": "duration as an integer number of minutes e.g. 60",
            "repeat_type":   "one of: 'once', 'daily', 'weekly'",
        },
        "optional": {
            "repeat_days": {
                "default":     None,
                "description": "REQUIRED when repeat_type is 'weekly'. Extract the day from what the user said — e.g. 'on Thursday' → 'Thu', 'every Monday and Wednesday' → 'Mon,Wed'. Use ONLY these abbreviations: Mon,Tue,Wed,Thu,Fri,Sat,Sun. Always a comma-separated string, never a list, never full day names.",
            },
            "event_type": {
                "default":     "lecture",
                "description": "one of: 'lecture', 'class', 'busy', 'other'. Default is 'lecture'. if the user didn't specify.",
            },
            "subject_name": {
                "default":     None,
                "description": "name of an existing subject this event belongs to. Leave null for general busy blocks.",
            },
            "end_date": {
                "default":     None,
                "description": "last occurrence date in YYYY-MM-DD format. Leave null if the event repeats indefinitely.",
            },
        },
    },
}



def validate_slots(intent: str, slots: dict) -> dict:
    """
    Checks the provided slots against what the intent requires.

    Args:
        intent (str):  e.g. "add_subject"
        slots  (dict): e.g. {"name": "Database Systems", "short_code": "DS"}
    Returns a dict with three keys:
        "valid"   (bool):       True if all required slots are present
        "filled"  (dict):       slots that were provided (including defaults for optional)
        "missing" (list[str]):  names of required slots that are missing
    """

    # check the intent exist.
    if intent not in TOOL_REGISTRY:
        return {
            "valid": False,
            "filled": {},
            "missing": [],
            "error": f"Unknown intent: {intent}",
        }

    tool = TOOL_REGISTRY[intent]

    #find which required slots are missing or empty/None
    missing = [
        slot for slot in tool["required"].keys()
        if slot not in slots or not slots[slot] or not str(slots[slot]).strip()
    ]

    # build the final slots dict with defaults for optional slots
    # start with the optional defaults, then override with what the user gave
    # also fall back to default if the value is empty/None (LLM sometimes returns '' or None)
    filled = {}
    for opt_name, opt_val in tool["optional"].items():
        opt_default = opt_val["default"] if isinstance(opt_val, dict) else opt_val
        value = slots.get(opt_name, opt_default)
        filled[opt_name] = value if value and str(value).strip() else opt_default

    # add all the required slots that were provided and non-empty
    for req_name in tool["required"].keys():
        if req_name not in missing:
            filled[req_name] = slots[req_name]

    # cross-field validation: weekly fixed events require repeat_days
    if intent == "add_fixed_event":
        if filled.get("repeat_type") == "weekly" and not filled.get("repeat_days"):
            missing.append("repeat_days")

    return {
        "valid": len(missing) == 0,
        "filled": filled,
        "missing": missing,
    }


# ---------------------------------------------------------------------------
# execute_tool(db, intent, slots)
# ---------------------------------------------------------------------------
# 
# Only call this AFTER validate_slots() returns valid=True.
#
# 
# ---------------------------------------------------------------------------

def execute_tool(db, intent: str, slots: dict) -> dict:
    """
    Actually calls the DatabaseManager method.
    Only call this AFTER validate_slots() returns valid=True.
    Args:
            db     (DatabaseManager): the database instance
            intent (str):             e.g. "add_subject"
            slots  (dict):            the filled slots from validate_slots()
    
     Returns a dict:
            "success" (bool):  did the DB call succeed?
            "message" (str):   human-readable result
    """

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

    elif intent == "add_task":
        # look up subject_id by name — LLM gives us the name, we resolve the ID in code
        subjects = db.get_subjects()
        subject_name_lower = filled["subject_name"].strip().lower()
        match = next(
            (s for s in subjects if s["name"].strip().lower() == subject_name_lower),
            None,
        )

        if match is None:
            return {
                "success": False,
                "message": f"Subject '{filled['subject_name']}' not found in database.",
            }

        ok = db.add_task(
            title=filled["title"],
            subject_id=match["id"],
            task_type="assignment",
            deadline=filled["deadline"],
            scheduled_days=filled["scheduled_days"],
            scheduled_time=filled["scheduled_time"],
            daily_minutes=int(filled["daily_minutes"]),
        )
        if ok:
            return {
                "success": True,
                "message": f"Added task '{filled['title']}' for {match['name']}",
            }
        else:
            return {
                "success": False,
                "message": f"Database error: could not add task '{filled['title']}'",
            }

    elif intent == "add_quick_task":
        # same subject lookup as add_task
        subjects = db.get_subjects()
        subject_name_lower = filled["subject_name"].strip().lower()
        match = next(
            (s for s in subjects if s["name"].strip().lower() == subject_name_lower),
            None,
        )

        if match is None:
            return {
                "success": False,
                "message": f"Subject '{filled['subject_name']}' not found in database.",
            }

        ok = db.add_task(
            title=filled["title"],
            subject_id=match["id"],
            task_type="quick",
        )
        if ok:
            return {
                "success": True,
                "message": f"Added quick task '{filled['title']}' for {match['name']}",
            }
        else:
            return {
                "success": False,
                "message": f"Database error: could not add quick task '{filled['title']}'",
            }

    elif intent == "add_fixed_event":
        # catch start_date coming as string "None" from LLM
        start_date = filled.get("start_date")
        if not start_date or str(start_date).strip().lower() == "none":
            return {
                "success": False,
                "message": "Start date is required to add a fixed event.",
            }

        # if repeat_type is weekly, repeat_days must be present
        repeat_type = filled.get("repeat_type", "").strip().lower()
        repeat_days = filled.get("repeat_days")
        if repeat_type == "weekly" and (not repeat_days or str(repeat_days).strip().lower() == "none"):
            return {
                "success": False,
                "message": "Repeat days are required for weekly events e.g. 'Mon,Wed,Fri'.",
            }

        # optional subject lookup — only if subject_name was provided
        subject_id = None
        subject_name = filled.get("subject_name")
        if subject_name and str(subject_name).strip().lower() != "none":
            subjects = db.get_subjects()
            match = next(
                (s for s in subjects if s["name"].strip().lower() == subject_name.strip().lower()),
                None,
            )
            if match is None:
                return {
                    "success": False,
                    "message": f"Subject '{subject_name}' not found in database.",
                }
            subject_id = match["id"]

        ok = db.add_fixed_event(
            title=filled["title"],
            start_date=start_date,
            start_time=filled["start_time"],
            duration_mins=int(filled["duration_mins"]),
            event_type=filled.get("event_type", "lecture"),
            repeat_type=repeat_type,
            repeat_days=repeat_days if repeat_type == "weekly" else None,
            end_date=filled.get("end_date") or None,
            subject_id=subject_id,
        )
        if ok:
            return {
                "success": True,
                "message": f"Added fixed event '{filled['title']}'",
            }
        else:
            return {
                "success": False,
                "message": f"Database error: could not add fixed event '{filled['title']}'",
            }

    elif intent == "edit_fixed_event":
        events = db.get_fixed_events()
        title_lower = filled["title"].strip().lower()
        match = next(
            (e for e in events if e["title"].strip().lower() == title_lower),
            None,
        )

        if match is None:
            return {
                "success": False,
                "message": f"Fixed event '{filled['title']}' not found in database.",
            }

        # resolve subject_name → subject_id if user provided a new subject
        subject_id = match["subject_id"]
        new_subject_name = filled.get("subject_name")
        if new_subject_name and str(new_subject_name).strip().lower() != "none":
            subjects = db.get_subjects()
            subject_match = next(
                (s for s in subjects if s["name"].strip().lower() == new_subject_name.strip().lower()),
                None,
            )
            if subject_match is None:
                return {
                    "success": False,
                    "message": f"Subject '{new_subject_name}' not found in database.",
                }
            subject_id = subject_match["id"]

        # merge: existing values as base, only override what the user provided
        updated_title      = filled.get("new_title") or match["title"]
        updated_start_date = filled.get("start_date") or match["start_date"]
        updated_start_time = filled.get("start_time") or match["start_time"]
        updated_duration   = int(filled.get("duration_mins") or match["duration_mins"])
        updated_event_type = filled.get("event_type") or match["event_type"]
        updated_repeat     = filled.get("repeat_type") or match["repeat_type"]
        updated_days       = filled.get("repeat_days") or match["repeat_days"]
        updated_end_date   = filled.get("end_date") or match["end_date"]

        ok = db.update_fixed_event(
            event_id=match["id"],
            title=updated_title,
            start_date=updated_start_date,
            start_time=updated_start_time,
            duration_mins=updated_duration,
            event_type=updated_event_type,
            repeat_type=updated_repeat,
            repeat_days=updated_days,
            end_date=updated_end_date,
            subject_id=subject_id,
        )
        if ok:
            return {
                "success": True,
                "message": f"Updated fixed event '{updated_title}'.",
            }
        else:
            return {
                "success": False,
                "message": f"Database error: could not update fixed event '{match['title']}'",
            }

    elif intent == "edit_task":
        # resolve subject
        subjects = db.get_subjects()
        subject_name_lower = filled["subject_name"].strip().lower()
        subject_match = next(
            (s for s in subjects if s["name"].strip().lower() == subject_name_lower),
            None,
        )

        if subject_match is None:
            return {
                "success": False,
                "message": f"Subject '{filled['subject_name']}' not found in database.",
            }

        # find the task by title within that subject
        tasks = db.get_tasks(subject_id=subject_match["id"])
        title_lower = filled["title"].strip().lower()
        task_match = next(
            (t for t in tasks if t["title"].strip().lower() == title_lower),
            None,
        )

        if task_match is None:
            return {
                "success": False,
                "message": f"Task '{filled['title']}' not found under '{subject_match['name']}'.",
            }

        # resolve new_subject_name → subject_id if user wants to move the task
        new_subject_id = task_match["subject_id"]
        new_subject_name = filled.get("new_subject_name")
        if new_subject_name and str(new_subject_name).strip().lower() != "none":
            new_subject_match = next(
                (s for s in subjects if s["name"].strip().lower() == new_subject_name.strip().lower()),
                None,
            )
            if new_subject_match is None:
                return {
                    "success": False,
                    "message": f"Subject '{new_subject_name}' not found in database.",
                }
            new_subject_id = new_subject_match["id"]

        # merge: existing values as base, only override what the user provided
        updated_title    = filled.get("new_title") or task_match["title"]
        updated_deadline = filled.get("deadline") or task_match["deadline"]
        updated_days     = filled.get("scheduled_days") or task_match["scheduled_days"]
        updated_time     = filled.get("scheduled_time") or task_match["scheduled_time"]
        updated_minutes  = int(filled.get("daily_minutes") or task_match["daily_minutes"])

        ok = db.update_task(
            task_id=task_match["id"],
            title=updated_title,
            subject_id=new_subject_id,
            task_type=task_match["task_type"],
            deadline=updated_deadline,
            daily_minutes=updated_minutes,
            scheduled_days=updated_days,
            scheduled_time=updated_time,
        )
        if ok:
            return {
                "success": True,
                "message": f"Updated task '{updated_title}'.",
            }
        else:
            return {
                "success": False,
                "message": f"Database error: could not update task '{task_match['title']}'",
            }

    elif intent == "delete_fixed_event":
        events = db.get_fixed_events()
        title_lower = filled["title"].strip().lower()
        match = next(
            (e for e in events if e["title"].strip().lower() == title_lower),
            None,
        )

        if match is None:
            return {
                "success": False,
                "message": f"Fixed event '{filled['title']}' not found in database.",
            }

        ok = db.delete_fixed_event(match["id"])
        if ok:
            return {
                "success": True,
                "message": f"Deleted fixed event '{match['title']}'.",
            }
        else:
            return {
                "success": False,
                "message": f"Database error: could not delete fixed event '{match['title']}'",
            }

    elif intent == "delete_task":
        # resolve subject first
        subjects = db.get_subjects()
        subject_name_lower = filled["subject_name"].strip().lower()
        subject_match = next(
            (s for s in subjects if s["name"].strip().lower() == subject_name_lower),
            None,
        )

        if subject_match is None:
            return {
                "success": False,
                "message": f"Subject '{filled['subject_name']}' not found in database.",
            }

        # find the task by title within that subject
        tasks = db.get_tasks(subject_id=subject_match["id"])
        title_lower = filled["title"].strip().lower()
        task_match = next(
            (t for t in tasks if t["title"].strip().lower() == title_lower),
            None,
        )

        if task_match is None:
            return {
                "success": False,
                "message": f"Task '{filled['title']}' not found under '{subject_match['name']}'.",
            }

        ok = db.delete_task(task_match["id"])
        if ok:
            return {
                "success": True,
                "message": f"Deleted task '{task_match['title']}' from '{subject_match['name']}'.",
            }
        else:
            return {
                "success": False,
                "message": f"Database error: could not delete task '{task_match['title']}'",
            }

    elif intent == "delete_subject":
        subjects = db.get_subjects()
        subject_name_lower = filled["subject_name"].strip().lower()
        match = next(
            (s for s in subjects if s["name"].strip().lower() == subject_name_lower),
            None,
        )

        if match is None:
            return {
                "success": False,
                "message": f"Subject '{filled['subject_name']}' not found in database.",
            }

        ok = db.delete_subject(match["id"])
        if ok:
            return {
                "success": True,
                "message": f"Deleted subject '{match['name']}' and all its tasks.",
            }
        else:
            return {
                "success": False,
                "message": f"Database error: could not delete subject '{match['name']}'",
            }

    # if we get here, the intent is in the registry but has no handler yet
    return {
        "success": False,
        "message": f"Intent '{intent}' is registered but not implemented yet",
    }


# ---------------------------------------------------------------------------
# # TEST SECTION
# # ---------------------------------------------------------------------------
# # Run this file directly:  python tools.py
# # It creates a real DB, feeds hardcoded JSON, and prints every step.
# # This is your debugger — change the test_input dict to try different cases.
# # ---------------------------------------------------------------------------

# if __name__ == "__main__":
#     from database import DatabaseManager

#     # --- setup ---
#     db = DatabaseManager()
#     db.create_tables()
#     db.migrate()

#     print("=" * 50)
#     print("TOOL EXECUTION PIPELINE TEST")
#     print("=" * 50)

#     # ---------------------------------------------------------------
#     # TEST 1: all slots provided (should succeed)
#     # ---------------------------------------------------------------
#     test_input = {
#         "intent": "add_subject",
#         "slots": {
#             "name": "Database Systems",
#             "short_code": "DS",
#             "color": "#3498db",
#         },
#     }

#     print(f"\n--- Test 1: All slots provided ---")
#     print(f"Input: {test_input}")

#     validation = validate_slots(test_input["intent"], test_input["slots"])
#     print(f"Validation: {validation}")

#     if validation["valid"]:
#         result = execute_tool(db, test_input["intent"], test_input["slots"])
#         print(f"Execution: {result}")
#     else:
#         print(f"Skipped execution — missing: {validation['missing']}")

#     # ---------------------------------------------------------------
#     # TEST 2: color missing (should still succeed — uses default)
#     # ---------------------------------------------------------------
#     test_input_2 = {
#         "intent": "add_subject",
#         "slots": {
#             "name": "Linear Algebra",
#             "short_code": "LA",
#         },
#     }

#     print(f"\n--- Test 2: Color missing (should use default) ---")
#     print(f"Input: {test_input_2}")

#     validation_2 = validate_slots(test_input_2["intent"], test_input_2["slots"])
#     print(f"Validation: {validation_2}")

#     if validation_2["valid"]:
#         result_2 = execute_tool(db, test_input_2["intent"], test_input_2["slots"])
#         print(f"Execution: {result_2}")
#     else:
#         print(f"Skipped execution — missing: {validation_2['missing']}")

#     # ---------------------------------------------------------------
#     # TEST 3: name missing (should fail validation)
#     # ---------------------------------------------------------------
#     test_input_3 = {
#         "intent": "add_subject",
#         "slots": {
#             "short_code": "XX",
#         },
#     }

#     print(f"\n--- Test 3: Name missing (should fail) ---")
#     print(f"Input: {test_input_3}")

#     validation_3 = validate_slots(test_input_3["intent"], test_input_3["slots"])
#     print(f"Validation: {validation_3}")

#     if validation_3["valid"]:
#         result_3 = execute_tool(db, test_input_3["intent"], test_input_3["slots"])
#         print(f"Execution: {result_3}")
#     else:
#         print(f"Skipped execution — missing: {validation_3['missing']}")

#     # ---------------------------------------------------------------
#     # Verify: print all subjects now in the database
#     # ---------------------------------------------------------------
#     print(f"\n--- Subjects in DB ---")
#     for s in db.get_subjects():
#         print(f"  id={s['id']}  name={s['name']}  code={s['short_code']}  color={s['color']}")

#     print("\n" + "=" * 50)
#     print("DONE")
#     print("=" * 50)
