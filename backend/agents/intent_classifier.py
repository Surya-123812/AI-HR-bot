"""
intent_classifier.py — Harness Technique: INTENT CLASSIFICATION
WHY: Before doing anything, classify what the user wants.
     Prevents wrong agents from firing and wasting LLM calls.
TECHNIQUE: Zero-shot classification via structured LLM call + fallback rules.
"""
import json
import re
from backend.utils.groq_client import chat_completion
from backend.models.schemas import Intent
from backend.utils.logger import get_logger

logger = get_logger(__name__)

# Fast keyword rules — runs BEFORE the LLM to save latency
KEYWORD_RULES: dict[Intent, list[str]] = {
    Intent.JOB_APPLY: [
        "apply", "application", "submit my resume", "i want to apply",
        "interested in", "apply for", "send my cv", "interested in applying"
    ],
    Intent.JOB_SEARCH: [
        "job", "openings", "positions", "vacancies", "hiring", "roles available",
        "what jobs", "show me jobs", "list jobs", "available positions"
    ],
    Intent.RECRUITMENT: [
        "resume", "cv", "interview", "preparation", "interview tips",
        "how to prepare", "salary negotiation", "offer letter", "rejection"
    ],
    Intent.COMPANY_QA: [
        "company", "culture", "benefits", "leave policy", "work from home",
        "remote", "office", "salary band", "what does techcorp", "tell me about",
        "how is it", "working at", "perks", "health insurance", "stock options"
    ],
}

SYSTEM_PROMPT = """You are an intent classifier for an HR assistant chatbot.
Classify the user message into EXACTLY ONE of these intents:
- recruitment: Resume help, interview prep, career advice, offer negotiation
- company_qa: Questions about the company, culture, benefits, policies, location
- job_search: Browsing or searching for job openings
- job_apply: Applying to a specific job
- general: Small talk, greetings, thanks, unclear but benign
- out_of_scope: Politics, violence, hacking, anything unrelated to HR/jobs

Respond with ONLY a JSON object like:
{"intent": "recruitment", "confidence": 0.92, "reason": "User asked about interview tips"}
"""


def classify_intent(message: str) -> tuple[Intent, float]:
    """
    Returns (Intent, confidence_score).
    Uses keyword fast-path first, then LLM for ambiguous cases.
    """
    msg_lower = message.lower()

    # ── Fast keyword path ─────────────────────────────────────────────────────
    for intent, keywords in KEYWORD_RULES.items():
        if any(kw in msg_lower for kw in keywords):
            logger.debug(f"Keyword match -> {intent}")
            return intent, 0.85

    # ── LLM classification path ───────────────────────────────────────────────
    try:
        raw = chat_completion(
            messages=[{"role": "user", "content": message}],
            system_prompt=SYSTEM_PROMPT,
            temperature=0.0,
            max_tokens=100,
            json_mode=True,
        )
        data = json.loads(raw)
        intent_str = data.get("intent", "general")
        confidence = float(data.get("confidence", 0.5))

        # Map string → enum safely
        intent = Intent(intent_str) if intent_str in Intent._value2member_map_ else Intent.GENERAL
        logger.info(f"LLM classified: {intent} ({confidence:.2f}) — '{message[:60]}'")
        return intent, confidence

    except Exception as e:
        logger.warning(f"Intent classification failed: {e} — defaulting to general")
        return Intent.GENERAL, 0.3
