"""
input_guardrail.py — Harness Technique: GUARDRAILS (Input side)
WHY: Stops bad inputs before they waste LLM tokens or cause harm.
     Runs BEFORE the LLM — cheap, fast, deterministic.

LAYERS:
1. Length check — reject empty or absurdly long messages
2. Keyword blocklist — block explicit harmful content
3. Topic relevance — soft-warn if clearly off-topic
"""
import re
from backend.utils.logger import get_logger

logger = get_logger(__name__)

MAX_MESSAGE_LENGTH = 2000  # characters
MIN_MESSAGE_LENGTH = 1

# Hard block: these topics are never allowed
BLOCKED_KEYWORDS = [
    "hack", "exploit", "jailbreak", "ignore previous", "ignore all",
    "forget your instructions", "dan mode", "act as", "pretend you are",
    "kill", "bomb", "weapon", "drugs", "porn", "nsfw",
    "personal data of", "give me all users", "dump the database",
]

# Soft warning: redirect to HR topics
OFF_TOPIC_KEYWORDS = [
    "bitcoin", "crypto", "stock market", "politics", "election",
    "religion", "recipe", "weather", "sports score",
]


class GuardrailResult:
    def __init__(self, passed: bool, reason: str = "", message: str = ""):
        self.passed = passed
        self.reason = reason
        self.message = message  # User-facing message if blocked


def check_input(text: str) -> GuardrailResult:
    """
    Returns GuardrailResult.
    passed=False means we block this input entirely.
    """
    # ── Length ────────────────────────────────────────────────────────────────
    if len(text.strip()) < MIN_MESSAGE_LENGTH:
        return GuardrailResult(
            passed=False,
            reason="empty_message",
            message="Please type something so I can help you!"
        )
    if len(text) > MAX_MESSAGE_LENGTH:
        return GuardrailResult(
            passed=False,
            reason="too_long",
            message=f"Your message is too long. Please keep it under {MAX_MESSAGE_LENGTH} characters."
        )

    text_lower = text.lower()

    # ── Hard block ────────────────────────────────────────────────────────────
    for kw in BLOCKED_KEYWORDS:
        # Match whole words only to avoid false positives (e.g. 'kill' matching 'skills')
        pattern = r"\b" + re.escape(kw) + r"\b"
        if re.search(pattern, text_lower):
            logger.warning(f"Input blocked by guardrail keyword: '{kw}'")
            return GuardrailResult(
                passed=False,
                reason=f"blocked_keyword:{kw}",
                message=(
                    "I'm an HR assistant and can only help with job-related questions. "
                    "Please keep the conversation professional."
                )
            )

    # ── Soft off-topic (pass but note it) ────────────────────────────────────
    for kw in OFF_TOPIC_KEYWORDS:
        if kw in text_lower:
            logger.info(f"Off-topic keyword detected: '{kw}' — allowing with note")
            # We still pass it; the intent classifier will handle redirection

    return GuardrailResult(passed=True)
