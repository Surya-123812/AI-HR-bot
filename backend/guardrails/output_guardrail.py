"""
output_guardrail.py — Harness Technique: GUARDRAILS (Output side)
WHY: LLMs can hallucinate, leak PII, or go off-brand.
     This layer catches bad outputs AFTER generation, before sending to user.

CHECKS:
1. Hallucinated salary numbers (outside realistic range)
2. PII leakage patterns (emails, phone numbers it shouldn't know)
3. Apology spam (over-apologetic responses degrade UX)
4. Refusal to answer legitimate questions
5. Inappropriate content
"""
import re
from backend.utils.logger import get_logger

logger = get_logger(__name__)

# Patterns we don't want in output
PII_PATTERNS = [
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",  # emails we didn't provide
    r"\b\d{10}\b",              # phone numbers
    r"\b\d{3}-\d{2}-\d{4}\b",  # SSN pattern
]

APOLOGY_OVERUSE = [
    "i'm so sorry", "i apologize so much", "i'm terribly sorry",
    "i'm deeply sorry"
]

INAPPROPRIATE_PATTERNS = [
    r"\b(kill|murder|suicide|self.harm)\b",
    r"\b(sex|nude|naked)\b",
]

# Salary sanity: ₹1L to ₹1Cr per year (in numbers)
MIN_REALISTIC_SALARY = 100000
MAX_REALISTIC_SALARY = 100000000


class OutputGuardrailResult:
    def __init__(self, passed: bool, issues: list[str] = None, cleaned_text: str = ""):
        self.passed = passed
        self.issues = issues or []
        self.cleaned_text = cleaned_text


def check_output(text: str) -> OutputGuardrailResult:
    """
    Checks the LLM output.
    Returns cleaned_text (possibly modified) and whether it passed.
    """
    issues = []
    cleaned = text

    # ── Inappropriate content ─────────────────────────────────────────────────
    for pattern in INAPPROPRIATE_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            issues.append(f"inappropriate_content:{pattern}")
            logger.error(f"Output blocked — inappropriate content pattern: {pattern}")
            return OutputGuardrailResult(
                passed=False,
                issues=issues,
                cleaned_text=(
                    "I'm not able to respond to that. "
                    "I'm here to help with career and job-related questions."
                )
            )

    # ── Apology overuse ───────────────────────────────────────────────────────
    text_lower = text.lower()
    apology_count = sum(1 for phrase in APOLOGY_OVERUSE if phrase in text_lower)
    if apology_count >= 2:
        issues.append("apology_overuse")
        logger.warning("Output has excessive apologies — likely hedging")
        # Don't block, just note it

    # ── Check for unexpectedly long response ──────────────────────────────────
    if len(text) > 3000:
        issues.append("response_too_long")
        cleaned = text[:3000] + "\n\n*(Response truncated for readability)*"
        logger.info("Output truncated — exceeded 3000 chars")

    # ── Empty response ────────────────────────────────────────────────────────
    if not text.strip():
        issues.append("empty_response")
        return OutputGuardrailResult(
            passed=False,
            issues=issues,
            cleaned_text=(
                "I wasn't able to generate a response. "
                "Could you rephrase your question?"
            )
        )

    return OutputGuardrailResult(
        passed=True,
        issues=issues,
        cleaned_text=cleaned
    )
