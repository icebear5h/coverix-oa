"""
Field-driven conversation service with conditions and repeatable groups.
Includes LLM router for intelligent post-answer routing.
"""

import re
import json
import httpx
from enum import Enum
from typing import Optional
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, AIMessage
from pydantic import BaseModel

from app.config import get_settings
from app.services.database import get_db
from app.services.tools import parse_vehicle_input, VEHICLE_TOOLS
from app.services.nhtsa import get_nhtsa


class RouteDecision(str, Enum):
    """Routing decisions after evaluating user response."""
    PROCEED = "proceed"      # Answer valid, move to next field
    REASK = "reask"          # Answer unclear/invalid, ask again
    HUMAN = "human"          # User wants human help or is frustrated


class RouterResult(BaseModel):
    """Result from the LLM router."""
    decision: RouteDecision
    reason: str
    extracted_value: Optional[str] = None
    confidence: float = 1.0


SYSTEM_PROMPT = """You are a friendly, professional insurance onboarding assistant for Coverix.
Your job is to collect information from the user in a conversational way.
Be concise but warm. Keep responses to 1-2 sentences when possible.
Don't repeat information the user has already provided.
If the user seems confused, gently guide them back to the current question.
Never make up or assume information - always ask the user."""


def format_field_schema(field_progress: list[dict], current_field_key: str) -> str:
    """Format field schema showing progress for LLM context."""
    lines = []
    for fp in field_progress:
        key = fp["key"]
        label = fp["label"]
        status = fp["status"]
        value = fp.get("value")

        if status == "completed":
            lines.append(f"  [DONE] {label}: {value}")
        elif key == current_field_key:
            lines.append(f"  [NOW] {label} <-- asking about this")
        else:
            lines.append(f"  [ ] {label}")

    return "\n".join(lines)


def format_conversation(messages: list, limit: int = 5) -> str:
    """Format recent conversation history for LLM context."""
    if not messages:
        return "(No conversation yet - this is the first message)"

    recent = messages[-limit:] if len(messages) > limit else messages
    lines = []
    for msg in recent:
        role = "User" if isinstance(msg, HumanMessage) else "Assistant"
        content = msg.content[:200] + "..." if len(msg.content) > 200 else msg.content
        lines.append(f"{role}: {content}")

    return "\n".join(lines)


def get_llm():
    settings = get_settings()
    return ChatOpenAI(
        api_key=settings.openai_api_key,
        model="gpt-4o-mini",
        temperature=0.3
    )


def evaluate_condition(condition_json: Optional[str], collected_data: dict) -> bool:
    """
    Evaluate a field condition against collected data.
    Returns True if condition is met (or no condition exists).
    """
    if not condition_json:
        return True

    try:
        condition = json.loads(condition_json)
        field_key = condition.get("field")
        field_value = collected_data.get(field_key, "").lower()

        if "equals" in condition:
            return field_value == condition["equals"].lower()
        if "not_equals" in condition:
            return field_value != condition["not_equals"].lower()
        if "contains" in condition:
            return condition["contains"].lower() in field_value
        if "not_contains" in condition:
            return condition["not_contains"].lower() not in field_value

        return True
    except (json.JSONDecodeError, KeyError, TypeError):
        return True


async def extract_vehicle_info(
    user_message: str, existing_vehicles: list[dict] = None
) -> tuple[Optional[str], bool, Optional[dict]]:
    """
    Extract and validate vehicle info using NHTSA API.
    Returns (value_string, is_valid, vehicle_details).
    Checks for duplicates against existing_vehicles in this session.
    """
    parsed = parse_vehicle_input(user_message)
    nhtsa = get_nhtsa()
    existing_vehicles = existing_vehicles or []

    if parsed["type"] == "vin":
        vin = parsed["vin"].upper()

        # Check for duplicate VIN in session
        for v in existing_vehicles:
            if v.get("vin", "").upper() == vin:
                return vin, False, {"error": "This vehicle has already been added to your application"}

        result = await nhtsa.decode_vin(vin)

        if result.get("valid"):
            # Return formatted string with vehicle details
            details = f"{result.get('year')} {result.get('make')} {result.get('model', '')} (VIN: {vin})"
            return details.strip(), True, {**result, "vin": vin}
        else:
            return vin, False, {"error": result.get("error", "Invalid VIN")}

    elif parsed["type"] == "ymm":
        year = parsed["year"]
        make = parsed["make"]
        model = parsed.get("model")

        result = await nhtsa.validate_year_make_model(year, make, model)

        if result.get("valid"):
            validated_make = result.get("make", make)
            validated_model = result.get("model", model)

            # Check for duplicate year/make/model in session
            for v in existing_vehicles:
                if (v.get("year") == year and
                    v.get("make", "").lower() == validated_make.lower() and
                    v.get("model", "").lower() == (validated_model or "").lower()):
                    return f"{year} {validated_make} {validated_model or ''}", False, {
                        "error": "This vehicle has already been added to your application"
                    }

            details = f"{year} {validated_make}"
            if validated_model:
                details += f" {validated_model}"
            return details, True, {"year": year, "make": validated_make, "model": validated_model}
        else:
            # Return with partial info and available models hint
            available = result.get("available_models", [])
            error_info = {
                "year": year,
                "make": make,
                "model": model,
                "error": result.get("error"),
                "available_models": available[:5]
            }
            return f"{year} {make} {model or ''}", False, error_info

    # Try to extract partial info even if we couldn't fully parse
    partial_info = {"error": "Could not parse vehicle information"}
    # Check for year pattern
    year_match = re.search(r'\b(19|20)\d{2}\b', user_message)
    if year_match:
        partial_info["year"] = year_match.group()
    # Check for common makes
    makes = ["toyota", "honda", "ford", "chevrolet", "chevy", "nissan", "bmw", "mercedes", "audi", "volkswagen", "hyundai", "kia", "subaru", "mazda", "lexus", "acura", "infiniti", "jeep", "dodge", "ram", "chrysler", "buick", "cadillac", "gmc", "lincoln", "tesla", "rivian", "porsche", "volvo", "jaguar", "land rover"]
    for make in makes:
        if make.lower() in user_message.lower():
            partial_info["make"] = make.title()
            break

    return None, False, partial_info


async def validate_with_llm(llm, value: str, field_type: str, context: str) -> bool:
    """Quick LLM call to validate if a value looks reasonable."""
    prompt = f"""Does this look like a valid {field_type}? Answer only YES or NO.

Value: "{value}"
Context: {context}

Answer:"""
    response = await llm.ainvoke([HumanMessage(content=prompt)])
    return response.content.strip().upper().startswith("YES")


async def validate_zip_code(zip_code: str) -> bool:
    """Validate US ZIP code format (5 digits or 5+4)."""
    zip_code = zip_code.strip().replace(" ", "")
    if re.match(r"^\d{5}(-\d{4})?$", zip_code):
        return True
    return False


async def validate_email_emailable(email: str) -> tuple[bool, Optional[str]]:
    """Validate email using Emailable API. Returns (is_valid, reason)."""
    settings = get_settings()
    if not settings.emailable_api_key:
        return True, None  # Skip if no API key configured

    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                "https://api.emailable.com/v1/verify",
                params={"email": email, "api_key": settings.emailable_api_key},
                timeout=10.0
            )
            data = response.json()

            state = data.get("state", "unknown")
            is_disposable = data.get("disposable", False)
            reason = data.get("reason")

            # Reject disposable emails
            if is_disposable:
                return False, "disposable email not allowed"

            # Accept deliverable, risky is borderline but ok
            if state in ["deliverable", "risky"]:
                return True, None

            return False, reason or f"email state: {state}"
    except Exception:
        # If API fails, fall back to accepting (don't block user)
        return True, None


async def extract_field_value(
    llm, messages: list, field: dict, existing_vehicles: list[dict] = None
) -> tuple[Optional[str], bool, Optional[dict]]:
    """Extract and validate a field value from user message.
    Returns (value, is_valid, extraction_context).
    extraction_context contains partial info and errors for better retry messages.
    """
    field_key = field["key"]
    field_type = field.get("field_type", "string")
    prompt_hint = field.get("prompt", "")
    user_message = messages[-1].content if messages else ""

    # Special handling for vehicle_info - use NHTSA API
    if field_key == "vehicle_info":
        value, is_valid, details = await extract_vehicle_info(user_message, existing_vehicles)
        if is_valid:
            return json.dumps(details) if details else value, True, details
        # Return details as context even on failure (contains partial info + error)
        return value, False, details

    extraction_prompt = f"""Based on the user's last message, extract the value for: {field["label"]}

    Field details:
    - Key: {field_key}
    - Type: {field_type}
    - Context: {prompt_hint}

    Rules:
    1. Return ONLY the extracted value, nothing else
    2. If you cannot extract a valid value, return exactly: NONE
    3. For numbers, return just the number
    4. For booleans, return "true" or "false"
    5. Be flexible but accurate

    User's message: "{user_message}"

    Extracted value:"""

    response = await llm.ainvoke([HumanMessage(content=extraction_prompt)])
    extracted = response.content.strip()

    # Clean up common LLM output artifacts
    extracted = extracted.strip('"\'')
    if extracted.startswith(":"):
        extracted = extracted[1:].strip()

    if extracted.upper() == "NONE" or not extracted:
        return None, False, None

    # Field-specific smart validation
    if field_key == "zip_code":
        if await validate_zip_code(extracted):
            return extracted, True, None
        return extracted, False, {"error": "Invalid ZIP code format"}

    if field_key == "full_name":
        is_valid = await validate_with_llm(llm, extracted, "person's full name", "for insurance application")
        return extracted, is_valid, None

    if field_key == "email":
        # Format check + Emailable API validation
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", extracted):
            return extracted, False, {"error": "Invalid email format"}
        is_valid, reason = await validate_email_emailable(extracted)
        return extracted, is_valid, {"error": reason} if not is_valid else None

    # Type-specific validation
    if field_type == "int":
        try:
            int(extracted.replace(",", ""))
            return extracted.replace(",", ""), True, None
        except ValueError:
            return extracted, False, {"error": "Expected a number"}
    elif field_type == "boolean":
        lower = extracted.lower()
        if lower in ["true", "yes", "yeah", "yep", "1"]:
            return "true", True, None
        elif lower in ["false", "no", "nope", "nah", "0"]:
            return "false", True, None
        return extracted, False, {"error": "Expected yes or no"}

    return extracted, True, None


async def generate_field_question(
    llm, field: dict, messages: list, field_progress: list[dict], vehicle_num: int = 0
) -> str:
    """Generate a natural question to collect a field."""
    field_key = field["key"]

    vehicle_context = ""
    if field.get("group_key") == "vehicle" and vehicle_num > 0:
        vehicle_context = f"\nNote: This is for vehicle #{vehicle_num + 1}."

    schema_view = format_field_schema(field_progress, field_key)
    conversation_history = format_conversation(messages)

    prompt = f"""{SYSTEM_PROMPT}

    ## Field Schema (what we're collecting):
    {schema_view}

    ## Conversation so far:
    {conversation_history}

    ## Current task:
    Ask for: {field['label']}
    Hint: {field['prompt']}{vehicle_context}

    ## Rules:
    - ONLY greet if there is NO conversation history above (first message)
    - Do NOT say "Hi there!" or any greeting if we've already been talking
    - Don't repeat information already discussed
    - Keep it to 1-2 sentences
    - Be conversational but efficient

    Generate your question:"""

    response = await llm.ainvoke([HumanMessage(content=prompt)])
    return response.content.strip()


async def generate_validation_retry(
    llm, field: dict, user_message: str, attempt: int, extraction_context: Optional[dict] = None
) -> str:
    """Generate a friendly retry message that acknowledges partial info."""
    field_key = field.get("key", "")

    # Build context about what we got vs what we need
    context_info = ""
    if extraction_context and field_key == "vehicle_info":
        got_parts = []
        need_parts = []

        if extraction_context.get("year"):
            got_parts.append(f"year ({extraction_context['year']})")
        else:
            need_parts.append("year")

        if extraction_context.get("make"):
            got_parts.append(f"make ({extraction_context['make']})")
        else:
            need_parts.append("make")

        if extraction_context.get("model"):
            got_parts.append(f"model ({extraction_context['model']})")
        else:
            need_parts.append("model")

        error = extraction_context.get("error", "")

        if got_parts:
            context_info = f"\nWe received: {', '.join(got_parts)}."
        if need_parts:
            context_info += f"\nStill need: {', '.join(need_parts)}."
        if error and "already been added" not in error:
            context_info += f"\nIssue: {error}"
        elif "already been added" in error:
            context_info = f"\n{error}"
    elif extraction_context and extraction_context.get("error"):
        context_info = f"\nIssue: {extraction_context['error']}"

    prompt = f"""The user provided "{user_message}" for {field['label']}.
    Field hint: {field['prompt']}
    Attempt #{attempt}.
    {context_info}

    Generate a brief, friendly message:
    1. If we got partial info, acknowledge what we received
    2. Clearly state what's still needed
    3. Be helpful about the format expected
    Keep it to 1-2 sentences."""

    response = await llm.ainvoke([HumanMessage(content=prompt)])
    return response.content.strip()


async def generate_completion_message(llm, collected_data: dict) -> str:
    """Generate a completion message."""
    prompt = f"""All required information has been collected:
    {json.dumps(collected_data, indent=2)}

    Generate a brief, warm completion message thanking the user.
    Let them know their application is complete. 2-3 sentences max."""

    response = await llm.ainvoke([HumanMessage(content=prompt)])
    return response.content.strip()


async def route_user_response(
    llm,
    user_message: str,
    field: dict,
    messages: list,
    extracted_value: Optional[str],
    is_valid: bool
) -> RouterResult:
    """
    LLM router that evaluates user response and decides next action.
    Uses the field's agent_hint for semantic guidance.

    Returns RouterResult with decision: PROCEED, REASK, or HUMAN.
    """
    agent_hint = field.get("agent_hint", "")
    field_label = field.get("label", field.get("key", ""))

    # Format recent conversation for context
    recent_msgs = messages[-3:] if len(messages) > 3 else messages
    conv_context = "\n".join([
        f"{'User' if isinstance(m, HumanMessage) else 'Assistant'}: {m.content[:150]}"
        for m in recent_msgs
    ])

    router_prompt = f"""You are a routing assistant. Analyze the user's response and decide the next action.

    ## Current Field
    - Collecting: {field_label}
    - Expected type: {field.get('field_type', 'string')}
    - Prompt hint: {field.get('prompt', '')}
    - Agent behavior hint: {agent_hint}

    ## Recent Conversation
    {conv_context}

    ## User's Latest Message
    "{user_message}"

    ## Extraction Result
    - Extracted value: {extracted_value if extracted_value else "None"}
    - Passed validation: {is_valid}

    ## Routing Rules
    1. HUMAN - Route to human if:
    - User explicitly asks for human/agent/person/representative
    - User expresses strong frustration, anger, or confusion (multiple failed attempts)
    - User says things like "this isn't working", "I give up", "let me talk to someone"
    - User has privacy concerns and doesn't want to continue

    2. REASK - Re-ask the question if:
    - The extracted value failed validation
    - User's response was unclear or off-topic
    - User asked a question instead of answering
    - Need clarification on the answer

    3. PROCEED - Move to next field if:
    - Valid answer was extracted
    - User provided the requested information

    ## Output Format
    Respond with EXACTLY this JSON format:
    {{"decision": "proceed|reask|human", "reason": "brief explanation", "confidence": 0.0-1.0}}

    Your routing decision:"""

    response = await llm.ainvoke([HumanMessage(content=router_prompt)])
    content = response.content.strip()

    # Parse JSON response
    try:
        # Handle markdown code blocks
        if "```" in content:
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
            content = content.strip()

        parsed = json.loads(content)
        decision_str = parsed.get("decision", "reask").lower()

        if decision_str == "proceed" and is_valid:
            decision = RouteDecision.PROCEED
        elif decision_str == "human":
            decision = RouteDecision.HUMAN
        else:
            decision = RouteDecision.REASK

        return RouterResult(
            decision=decision,
            reason=parsed.get("reason", ""),
            extracted_value=extracted_value if is_valid else None,
            confidence=float(parsed.get("confidence", 0.8))
        )
    except (json.JSONDecodeError, KeyError, ValueError):
        # Fallback: if extraction was valid, proceed; otherwise reask
        if is_valid and extracted_value:
            return RouterResult(
                decision=RouteDecision.PROCEED,
                reason="Valid answer extracted",
                extracted_value=extracted_value,
                confidence=0.7
            )
        return RouterResult(
            decision=RouteDecision.REASK,
            reason="Could not parse routing response",
            confidence=0.5
        )


async def fetch_quotes() -> list[dict]:
    """Fetch multiple quotes from zenquotes API."""
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                "https://zenquotes.io/api/quotes",
                timeout=5.0
            )
            if response.status_code == 200:
                quotes = response.json()
                return [
                    {"quote": q.get("q", ""), "author": q.get("a", "Unknown")}
                    for q in quotes[:10]  # Get up to 10 quotes
                    if q.get("q")
                ]
    except Exception:
        pass
    return []


async def select_best_quote(llm, quotes: list[dict], user_message: str, context: str) -> Optional[dict]:
    """Use LLM to select the most relevant quote for the user's situation."""
    if not quotes:
        return None

    quotes_text = "\n".join([
        f"{i+1}. \"{q['quote']}\" - {q['author']}"
        for i, q in enumerate(quotes)
    ])

    prompt = f"""Select the quote that would be most comforting and relevant for this user.

    User's situation: They were frustrated/wanted human help while providing insurance information.
    Their message: "{user_message}"
    Context: {context}

    Available quotes:
    {quotes_text}

    Respond with ONLY the number (1-{len(quotes)}) of the best quote. Just the number, nothing else."""

    response = await llm.ainvoke([HumanMessage(content=prompt)])
    try:
        idx = int(response.content.strip()) - 1
        if 0 <= idx < len(quotes):
            return quotes[idx]
    except (ValueError, IndexError):
        pass
    return quotes[0] if quotes else None


async def generate_human_handoff_message(llm, user_message: str, field: dict) -> str:
    """Generate a message when routing to human support, with a contextually selected quote."""
    # Fetch quotes and select the best one
    quotes = await fetch_quotes()
    best_quote = await select_best_quote(
        llm, quotes, user_message,
        f"collecting {field.get('label', 'information')}"
    ) if quotes else None

    quote_section = ""
    if best_quote:
        quote_section = f'\n\nWhile you wait, here\'s something to think about:\n"{best_quote["quote"]}" - {best_quote["author"]}'

    prompt = f"""The user wants to speak with a human representative while we were collecting: {field.get('label', '')}

    Their message: "{user_message}"

    Generate a brief, empathetic message:
    1. Acknowledge their request
    2. Let them know a team member will reach out soon
    3. Reassure them their information is safe
    Keep it to 2-3 sentences."""

    response = await llm.ainvoke([HumanMessage(content=prompt)])
    base_message = response.content.strip()

    return base_message + quote_section


async def get_next_valid_field(db, session_id: str) -> Optional[dict]:
    """
    Get the next field that should be collected, accounting for conditions.
    Skips fields whose conditions are not met.
    """
    while True:
        field = await db.get_next_field(session_id)
        if not field:
            return None

        # Get collected data to evaluate condition
        group_index = field.get("group_index", 0)
        group_key = field.get("group_key")

        if group_key:
            collected = await db.get_group_data(session_id, group_key, group_index)
        else:
            collected = await db.get_collected_data(session_id)

        # Check condition
        condition = field.get("condition")
        if evaluate_condition(condition, collected):
            return field
        else:
            # Condition not met - skip this field
            await db.skip_field(session_id, field["key"], group_index)


async def process_message(session_id: str, _user_id: str, user_message: str) -> dict:
    """Process a user message using the field protocol."""
    db = get_db()
    llm = get_llm()

    # Get session
    session = await db.get_session(session_id)
    if not session:
        raise ValueError(f"Session {session_id} not found")

    if session.get("state") == "complete":
        return {
            "session_id": session_id,
            "message": "Your application is already complete. We'll be in touch soon!",
            "state": "complete",
            "is_complete": True
        }

    # Get message history
    db_messages = await db.get_messages(session_id)
    messages = [
        HumanMessage(content=m.content) if m.role == "user" else AIMessage(content=m.content)
        for m in db_messages
    ]

    if user_message:
        messages.append(HumanMessage(content=user_message))
        await db.add_message(session_id, "user", user_message)

    # Get next field (skipping those with unmet conditions)
    current_field = await get_next_valid_field(db, session_id)

    # All done?
    if not current_field:
        collected = await db.get_collected_data(session_id)
        completion_msg = await generate_completion_message(llm, collected)
        await db.update_session_state(session_id, "complete")
        await db.add_message(session_id, "assistant", completion_msg)
        return {
            "session_id": session_id,
            "message": completion_msg,
            "state": "complete",
            "is_complete": True
        }

    group_index = current_field.get("group_index", 0)
    field_key = current_field["key"]

    # If user sent a message, extract value and route through LLM router
    if user_message:
        # For vehicle fields, get existing vehicles to check for duplicates
        existing_vehicles = None
        if field_key == "vehicle_info":
            existing_vehicles = await db.get_vehicles(session_id)

        # Extract value from user's response
        extracted_value, is_valid, extraction_context = await extract_field_value(llm, messages, current_field, existing_vehicles)

        # Route through LLM to decide next action
        route_result = await route_user_response(
            llm=llm,
            user_message=user_message,
            field=current_field,
            messages=messages,
            extracted_value=extracted_value,
            is_valid=is_valid
        )

        # Handle routing decision
        if route_result.decision == RouteDecision.HUMAN:
            # User wants human help - generate handoff message
            handoff_msg = await generate_human_handoff_message(llm, user_message, current_field)
            await db.update_session_state(session_id, "awaiting_human")
            await db.add_message(session_id, "assistant", handoff_msg)

            return {
                "session_id": session_id,
                "message": handoff_msg,
                "state": "awaiting_human",
                "is_complete": False,
                "current_field": field_key,
                "routed_to_human": True,
                "route_reason": route_result.reason
            }

        elif route_result.decision == RouteDecision.PROCEED:
            # Valid answer - mark complete and move to next field
            await db.mark_field_complete(session_id, field_key, route_result.extracted_value, group_index)

            # Special handling: add_another_vehicle
            if field_key == "add_another_vehicle" and route_result.extracted_value.lower() == "true":
                await db.add_vehicle_group(session_id)

            # Get next field
            next_field = await get_next_valid_field(db, session_id)

            if next_field:
                next_group_index = next_field.get("group_index", 0)
                field_progress = await db.get_field_progress(session_id)
                question = await generate_field_question(llm, next_field, messages, field_progress, next_group_index)
                await db.update_session_current_field(session_id, next_field["key"])
                await db.add_message(session_id, "assistant", question)

                return {
                    "session_id": session_id,
                    "message": question,
                    "state": "collecting",
                    "is_complete": False,
                    "current_field": next_field["key"]
                }
            else:
                # All done
                collected = await db.get_collected_data(session_id)
                completion_msg = await generate_completion_message(llm, collected)
                await db.update_session_state(session_id, "complete")
                await db.add_message(session_id, "assistant", completion_msg)
                return {
                    "session_id": session_id,
                    "message": completion_msg,
                    "state": "complete",
                    "is_complete": True
                }

        else:  # RouteDecision.REASK
            # Need to re-ask - generate retry message
            await db.update_field_progress(
                session_id, field_key,
                increment_attempts=True,
                group_index=group_index
            )
            attempts = current_field.get("attempts", 0) + 1
            retry_msg = await generate_validation_retry(llm, current_field, user_message, attempts, extraction_context)
            await db.add_message(session_id, "assistant", retry_msg)

            return {
                "session_id": session_id,
                "message": retry_msg,
                "state": "collecting",
                "is_complete": False,
                "current_field": field_key,
                "validation_error": True,
                "route_reason": route_result.reason
            }

    # No user message - fresh start, ask first question
    field_progress = await db.get_field_progress(session_id)
    question = await generate_field_question(llm, current_field, messages, field_progress, group_index)
    await db.update_session_current_field(session_id, field_key)
    await db.add_message(session_id, "assistant", question)

    return {
        "session_id": session_id,
        "message": question,
        "state": "collecting",
        "is_complete": False,
        "current_field": field_key
    }


async def start_session(user_id: str) -> dict:
    """Create a new session and return the first message."""
    db = get_db()
    session_id = await db.create_session(user_id)
    return await process_message(session_id, user_id, "")
