"""
orchestrator.py — Master agent pipeline (all 11 harness layers).

KEY FIX: [RESUME_TEXT] prefix is stripped early so resume text is never
misclassified by the intent classifier as RECRUITMENT advice.
"""
from sqlalchemy.orm import Session
from backend.models.schemas import ChatMessage, ChatResponse, Intent
from backend.agents.intent_classifier import classify_intent
from backend.agents.context_builder import build_context
from backend.agents.tool_orchestrator import orchestrate_tools
from backend.agents.human_handoff import should_handoff, log_handoff, get_handoff_response
from backend.guardrails.input_guardrail import check_input
from backend.guardrails.output_guardrail import check_output
from backend.verification.response_verifier import verify_response
from backend.memory.session_memory import (
    get_history, add_turn, get_facts, set_fact,
    set_last_intent, get_last_intent, get_application_state, set_application_state
)
from backend.memory.long_term_memory import load_facts, extract_and_save_facts
from backend.utils.groq_client import chat_completion
from backend.utils.logger import get_logger
import re

logger = get_logger(__name__)

# Prefix sent by frontend when resume is uploaded — must match chat_handler.py and index.html
RESUME_SIGNAL = "[RESUME_TEXT]"

APPLICATION_STEPS = {
    "job":             "Which job are you applying for?",
    "name":            "What is your full name?",
    "email":           "What is your email address?",
    "experience":      "How many years of experience do you have?",
    "resume":          "Please upload your resume (PDF or TXT).",
    "additional_info": "Is there anything else you'd like HR to know?",
    "completed":       "Thank you. Your application has been submitted successfully.",
}


async def process_message(request: ChatMessage, db: Session) -> ChatResponse:
    session_id = request.session_id
    message = request.message
    logger.info(f"[{session_id[:8]}] Processing: '{message[:80]}'")

    # ── STEP 1: INPUT GUARDRAIL ───────────────────────────────────────────────
    guardrail = check_input(message)
    if not guardrail.passed:
        logger.info(f"Input blocked: {guardrail.reason}")
        return ChatResponse(
            session_id=session_id,
            reply=guardrail.message,
            intent=Intent.OUT_OF_SCOPE,
            confidence=1.0,
        )

    # ── RESUME SIGNAL STRIP ───────────────────────────────────────────────────
    # If frontend prefixed the message with [RESUME_TEXT], strip it and mark as
    # a JOB_APPLY intent so the intent classifier is bypassed entirely.
    # This prevents resume text from being classified as RECRUITMENT advice.
    is_resume = message.startswith(RESUME_SIGNAL)
    if is_resume:
        message = message[len(RESUME_SIGNAL):].strip()
        # Store a short excerpt in session for context
        set_fact(session_id, "resume_text", message[:800])
        add_turn(session_id, "user", "[Resume file uploaded]")
        # chat_handler handles the workflow step progression — just ACK here
        return ChatResponse(
            session_id=session_id,
            reply="__resume_ack__",  # sentinel — chat_handler replaces this
            intent=Intent.JOB_APPLY,
            confidence=0.99,
        )

    # ── STEP 2: LOAD MEMORY ───────────────────────────────────────────────────
    history = get_history(session_id)
    session_facts = get_facts(session_id)
    long_term_facts = load_facts(db, session_id)
    all_facts = {**long_term_facts, **session_facts}

    # ── STEP 3: INTENT CLASSIFICATION ─────────────────────────────────────────
    intent, confidence = classify_intent(message)
    last_intent_val = get_last_intent(session_id)

    # Simple confirmation words inherit last intent
    if intent == Intent.GENERAL and message.lower().strip() in (
        "yes", "no", "y", "n", "sure", "ok", "yep", "confirm", "proceed", "go ahead"
    ):
        if history:
            last_msg = history[-1]["content"].lower()
            if "apply" in last_msg or "application" in last_msg:
                intent = Intent.JOB_APPLY
        if intent == Intent.GENERAL and last_intent_val:
            try:
                intent = Intent(last_intent_val)
            except ValueError:
                pass

    # Preserve JOB_APPLY when user provides application details mid-flow
    if last_intent_val == Intent.JOB_APPLY.value and intent in (Intent.RECRUITMENT, Intent.GENERAL):
        signals = ["@", "my name", "i am", "years experience", "years of experience"]
        if any(p in message.lower() for p in signals):
            intent = Intent.JOB_APPLY

    set_last_intent(session_id, intent.value)
    add_turn(session_id, "user", message)
    logger.info(f"[{session_id[:8]}] Intent: {intent} ({confidence:.2f})")

    # ── STEP 4: HUMAN HANDOFF CHECK ───────────────────────────────────────────
    needs_handoff, handoff_reason = should_handoff(message, confidence)
    if needs_handoff:
        logger.info(f"Human handoff triggered: {handoff_reason}")
        log_handoff(db, session_id, handoff_reason, history + [{"role": "user", "content": message}])
        reply = get_handoff_response(handoff_reason)
        add_turn(session_id, "assistant", reply)
        return ChatResponse(
            session_id=session_id, reply=reply,
            intent=intent, confidence=confidence, requires_human=True,
        )

    # ── STEP 5: TOOL ORCHESTRATION ────────────────────────────────────────────
    # Extract job ID if mentioned
    job_id_match = re.search(
        r"\b(?:job|id|position|role|post)\b\s*(?:id|#|number)?\s*[:#=]?\s*(\d+)",
        message, re.IGNORECASE
    )
    if job_id_match:
        job_id = int(job_id_match.group(1))
        set_fact(session_id, "job_id", job_id)
        all_facts["job_id"] = job_id

    extract_and_save_facts(db, session_id, message, "")
    session_facts = get_facts(session_id)
    long_term_facts = load_facts(db, session_id)
    all_facts = {**long_term_facts, **session_facts}

    def _safe_int(val) -> int:
        if val is None: return 0
        try:
            if isinstance(val, str):
                digits = "".join(c for c in val.split('.')[0].strip() if c.isdigit())
                return int(digits) if digits else 0
            return int(val)
        except (ValueError, TypeError):
            return 0

    app_state = get_application_state(session_id) or {}
    if not app_state:
        app_state = {
            "session_id": session_id,
            "job_id": _safe_int(all_facts.get("job_id")) or None,
            "candidate_name": all_facts.get("candidate_name"),
            "candidate_email": all_facts.get("candidate_email"),
            "years_of_experience": _safe_int(all_facts.get("years_of_experience")),
        }
    else:
        for key, fact_key in [
            ("job_id", "job_id"), ("candidate_name", "candidate_name"),
            ("candidate_email", "candidate_email"),
        ]:
            if all_facts.get(fact_key):
                v = all_facts[fact_key]
                app_state[key] = _safe_int(v) if key == "job_id" else v
        if all_facts.get("years_of_experience"):
            app_state["years_of_experience"] = _safe_int(all_facts["years_of_experience"])

    set_application_state(session_id, app_state)
    tool_result = orchestrate_tools(intent, message, all_facts, app_state)

    # ── STEP 6: CONTEXT ENGINEERING ───────────────────────────────────────────
    system_prompt, messages = build_context(
        intent=intent,
        message=message,
        session_memory=all_facts,
        retrieved_docs=tool_result.data.get("retrieved_docs", []),
        conversation_history=history,
        extra_context=tool_result.context if tool_result.context else None,
    )

    # ── STEP 7: LLM CALL ─────────────────────────────────────────────────────
    try:
        raw_reply = chat_completion(
            messages=messages,
            system_prompt=system_prompt,
            temperature=0.3,
            max_tokens=800,
        )
    except Exception as e:
        logger.error(f"LLM call failed: {e}")
        return ChatResponse(
            session_id=session_id,
            reply="I'm having trouble connecting right now. Please try again in a moment.",
            intent=intent,
            confidence=0.0,
        )

    # ── STEP 8: VERIFICATION ─────────────────────────────────────────────────
    verification = verify_response(raw_reply, intent.value)
    if not verification.verified and verification.corrections:
        raw_reply += (
            "\n\n> ⚠️ *Please verify: "
            + "; ".join(verification.corrections) + "*"
        )

    # ── STEP 9: OUTPUT GUARDRAIL ──────────────────────────────────────────────
    output_check = check_output(raw_reply)
    final_reply = output_check.cleaned_text

    # ── STEP 10: MEMORY SAVE ─────────────────────────────────────────────────
    add_turn(session_id, "assistant", final_reply)
    extract_and_save_facts(db, session_id, message, final_reply)

    # ── STEP 11: RETURN ───────────────────────────────────────────────────────
    return ChatResponse(
        session_id=session_id,
        reply=final_reply,
        intent=intent,
        confidence=confidence,
        tools_used=tool_result.tools_used,
        requires_human=False,
        sources=tool_result.data.get("retrieved_docs", [])[:2],
        metadata={
            "verification_confidence": verification.confidence,
            "output_issues": output_check.issues,
        }
    )
