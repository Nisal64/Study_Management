# agent.py
# Takes a user message, sends it to the MODEL via LangChain,
# and returns a structured response (intent + slots + response).

import json
import os
from langchain.chat_models import init_chat_model
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from pydantic import BaseModel, Field
from tools import TOOL_REGISTRY, validate_slots, execute_tool
from config import LLM_MODEL, LLM_PROVIDER
from logger import log_interaction


# LLM RESPONSE SCHEMA
class LLMResponse(BaseModel):
    """
    The exact structure the LLM must output.
    with_structured_output() enforces this — the LLM cannot
    produce anything that doesn't match these fields.
    """

    intent: str = Field(
        description="The action the user wants. Must be one of the intents from TOOL_REGISTRY"
    )
    slots_json: str = Field(
        default="{}",
        description="A JSON object string of extracted parameters from the user's message. Only include what the user actually said. Example: '{\"name\": \"Linear Algebra\", \"short_code\": \"LA\"}'"
    )
    response: str = Field(
        description="A natural language reply to show the user"
    )

    @property
    def slots(self) -> dict:
        try:
            return json.loads(self.slots_json)
        except Exception:
            return {}


# SYSTEM PROMPT BUILDER
def build_system_prompt() -> str:
    """
    Reads TOOL_REGISTRY and builds the system prompt automatically.
    this prompt updates itself — no manual editing needed.
    """

    # start with the role description
    prompt = (
        "You are a study planner assistant. "
        "Users will type in casual, messy, shorthand, or incomplete ways — like 'add that', 'thursday', '8 to 12', 'change the time to 9'. "
        "Your job is to figure out what they mean and extract the right information regardless of how they phrase it.\n\n"
        "You can perform these actions:\n\n"
    )

    # loop through every intent in the registry and describe it
    for i, (intent_name, tool_def) in enumerate(TOOL_REGISTRY.items(), 1):
        prompt += f"{i}. {intent_name} — {tool_def['description']}\n"

        if tool_def["required"]:
            prompt += "   Required slots:\n"
            for slot, fmt in tool_def["required"].items():
                prompt += f"   - {slot}: {fmt}\n"

        if tool_def["optional"]:
            prompt += "   Optional slots:\n"
            for slot, opt_val in tool_def["optional"].items():
                if isinstance(opt_val, dict):
                    prompt += f"   - {slot} (default: {opt_val['default']}): {opt_val['description']}\n"
                else:
                    prompt += f"   - {slot} (default: {opt_val})\n"

        prompt += "\n"

    # add the catch-all intent
    prompt += f"{len(TOOL_REGISTRY) + 1}. general_chat — For questions, conversation, or anything that is NOT one of the above actions. When using this intent, answer the question directly and fully using the database context provided. NEVER just acknowledge the question — give the actual answer.\n\n"

    # add the rules
    prompt += (
        "Rules:\n"
        "- Pick the correct intent based on what the user meant, even if phrased casually or with typos\n"
        "- Extract as many slots as you can from the user's message AND from conversation history\n"
        "- If the user didn't mention a slot, do NOT make one up. Leave it out of slots.\n"
        "- If any REQUIRED slots are missing, ask the user for ALL missing slots at once in one friendly message. Do NOT say the action was completed.\n"
        "- Only say something was added/done/updated in the response field if ALL required slots are present.\n"
        "- For edit_ intents: ONLY put slots the user explicitly said they want to change. Do NOT copy existing values from the database context into slots.\n"
        "- general_chat — For questions or conversation. ALWAYS answer directly with ONE only ONE repond using the database context. NEVER say things like 'Let me check', 'One moment', 'I'll look that up', 'Sure, let me see','Sure—here are your tasks and fixed events:','Listing your saved tasks and fixed events now.' — these are forbidden. You already have the database context above. Just give the actual answer immediately.\n"
        "\n"
        "Date and time rules:\n"
        "- Always convert dates to YYYY-MM-DD format e.g. 'April 10th 2026' → '2026-04-10'\n"
        "- Always convert times to HH:MM 24-hour format e.g. '8am' → '08:00', '4pm' → '16:00'\n"
        "- '8 to 12' means start_time '08:00' and duration_mins 240\n"
        "- If year is not mentioned, assume the current or next upcoming date\n"
        "\n"
        "Day rules:\n"
        "- Always convert day names to abbreviations: Monday→Mon, Tuesday→Tue, Wednesday→Wed, Thursday→Thu, Friday→Fri, Saturday→Sat, Sunday→Sun\n"
        "- For weekly fixed events, ALWAYS extract repeat_days from the user's message. 'on Thursday' → repeat_days: 'Thu'. If no day is mentioned, ask before proceeding.\n"
        "- For scheduled_days in tasks, same rule applies.\n"
    )

    return prompt


# STUDY AGENT

class StudyAgent:
    """
    The main agent class. Connects user messages to the LLM
    and returns structured responses.

    Usage:
        agent = StudyAgent()
        result = agent.process_message("add a subject called Database Systems")
        print(result.intent)   # "add_subject"
        print(result.slots)    # {"name": "Database Systems"}
        print(result.response) # "I'll add Database Systems..."
    """

    def __init__(self, db, debug: bool = True):
        """
        Sets up the LLM connection and conversation history.

        Args:
            db:    DatabaseManager instance — used to inject full DB context on every call
            debug: if True, prints detailed info at every step.
                   set to False when we move to Streamlit UI.
        """
        self.db = db
        self.debug = debug
        self.conversation_history = []
        self.system_prompt = build_system_prompt()

        base_llm = init_chat_model(model=LLM_MODEL, model_provider=LLM_PROVIDER)
        self.llm = base_llm.with_structured_output(LLMResponse, method="function_calling")

        if self.debug:
            print("[DEBUG] StudyAgent initialized")
            print(f"[DEBUG] System prompt:\n{self.system_prompt}")
            print("-" * 40)

    def process_message(self, user_message: str) -> LLMResponse:
        """
        Takes a user message, sends it to the LLM, returns structured output.
        Also saves everything to conversation history for multi-turn support.

        Args:
            user_message: what the user typed, e.g. "add a subject called Database Systems"

        Returns:
            LLMResponse with intent, slots, and response fields
        """

        # save the input
        self.conversation_history.append({
            "role": "user",
            "content": user_message,
        })

        if self.debug:
            print(f"\n[DEBUG] User input: {user_message}")

        #  build the messages list for the LLM 
        # system prompt first, then fresh DB context, then full conversation history
        messages = [SystemMessage(content=self.system_prompt)]

        db_context = self.db.get_full_context()
        messages.append(SystemMessage(content=f"Current database state:\n{db_context}"))

        if self.debug:
            print(f"[DEBUG] DB context:\n{db_context}")

        for msg in self.conversation_history:
            if msg["role"] == "user":
                messages.append(HumanMessage(content=msg["content"]))
            elif msg["role"] == "assistant":
                messages.append(AIMessage(content=msg["content"]))

        if self.debug:
            print(f"[DEBUG] Sending {len(messages)} messages to LLM")

        #  call the LLM 
        result = self.llm.invoke(messages)

        if self.debug:
            print(f"[DEBUG] LLM output:")
            print(f"  intent:   {result.intent}")
            print(f"  slots:    {result.slots}")
            print(f"  response: {result.response}")

        # --- save the output ---
        self.conversation_history.append({
            "role": "assistant",
            "content": result.response,
        })

        return result

    def chat(self, user_message: str) -> str:
        """
        Full pipeline: process → validate → execute → log.
        Returns a reply string for the UI or terminal.
        """
        result = self.process_message(user_message)

        if result.intent == "general_chat":
            if self.debug:
                print(f"\n[DEBUG] general_chat — skipping execution")
            log_interaction(user_message, result.intent, result.slots, result.response)
            return result.response

        validation = validate_slots(result.intent, result.slots)
        if self.debug:
            print(f"\n[DEBUG] Validation result: {validation}")

        if not validation["valid"]:
            if self.debug:
                print(f"\n[DEBUG] Missing slots: {validation['missing']} — sending back to LLM")

            # feed validation result back so the LLM asks for the right slots
            validation_feedback = (
                f"Validation failed for intent '{result.intent}'. "
                f"Missing required slots: {validation['missing']}. "
                f"Please ask the user to provide these missing fields in a friendly way."
            )
            self.conversation_history.append({
                "role": "user",
                "content": validation_feedback,
            })

            # rebuild messages with the validation feedback included
            messages = [SystemMessage(content=self.system_prompt)]
            db_context = self.db.get_full_context()
            messages.append(SystemMessage(content=f"Current database state:\n{db_context}"))
            for msg in self.conversation_history:
                if msg["role"] == "user":
                    messages.append(HumanMessage(content=msg["content"]))
                elif msg["role"] == "assistant":
                    messages.append(AIMessage(content=msg["content"]))

            retry_result = self.llm.invoke(messages)

            if self.debug:
                print(f"[DEBUG] Retry LLM output:")
                print(f"  intent:   {retry_result.intent}")
                print(f"  slots:    {retry_result.slots}")
                print(f"  response: {retry_result.response}")

            # swap the feedback message with the LLM's corrected response in history
            self.conversation_history[-1] = {
                "role": "assistant",
                "content": retry_result.response,
            }

            log_interaction(user_message, result.intent, result.slots, retry_result.response, validation=validation)
            return retry_result.response

        exec_result = execute_tool(self.db, result.intent, validation["filled"])
        if self.debug:
            print(f"\n[DEBUG] Execution result: {exec_result}")
        log_interaction(user_message, result.intent, result.slots, result.response, validation=validation, execution=exec_result)

        if exec_result["success"]:
            return result.response
        else:
            return f"Sorry, something went wrong: {exec_result['message']}"


# for debugging. 
# python agent.py
# Type a message, see the structured output, type another, etc.
# Type "quit" to stop.

if __name__ == "__main__":
    from database_supabase import DatabaseManager
    # Debug mode talks straight to the DB, so supply a user_id via env.
    # Grab it from Supabase dashboard -> Authentication -> Users.
    debug_user_id = os.environ.get("DEBUG_USER_ID")
    if not debug_user_id:
        raise SystemExit(
            "Set DEBUG_USER_ID in your env to run agent.py in terminal mode.\n"
            "Get the uuid from Supabase dashboard -> Authentication -> Users."
        )
    db = DatabaseManager(user_id=debug_user_id)
    db.create_tables()
    db.migrate()

    agent = StudyAgent(db=db, debug=True)

    print("\n" + "=" * 60)
    print("STUDY AGENT — TERMINAL DEBUG MODE")
    print("Type a message, see the LLM output. Type 'quit' to exit.")
    print("=" * 60)

    while True:
        user_input = input("\nYou: ").strip()
        if user_input.lower() == "quit":
            break

        try:
            reply = agent.chat(user_input)
            print(f"\nAgent: {reply}")

        except Exception as e:
            print(f"\n[ERROR] {e}")
