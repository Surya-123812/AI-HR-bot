"""
human_handoff.py — Harness Technique: HUMAN IN THE LOOP
WHY: AI shouldn't handle everything. Offer escalation when:
     - Confidence is too low
     - User is frustrated (sentiment signals)
     - Topic requires legal/compliance knowledge
     - User explicitly asks for a human
     - Sensitive situations (disability accommodation, harassment reports)

WHAT HAPPENS ON HANDOFF:
1. Log the conversation summary to DB (HumanHandoffLog)
2. Return a response telling user a human will follow up
3. (In production: trigger Slack/email notification to HR team)
"""
from sqlalchemy.orm import Session
from backend.db.database import HumanHandoffLog
from backend.config import get_settings
from backend.utils.logger import get_logger
import re

settings = get_settings()
logger = get_logger(__name__)

# Triggers that force a human handoff regardless of confidence
MANDATORY_HANDOFF_TRIGGERS = [
    "harassment", "discrimination", "disability accommodation",
    "speak to a human", "talk to a real person", "contact hr",
    "file a complaint", "legal action", "visa sponsorship",
    "background check problem", "offer retracted",
    "call with hr", "talk to hr", "speak with hr",
    "call with your hr", "talk to your hr", "speak to your hr",
    "call with a human",
]

# Soft triggers that increase likelihood of handoff
SOFT_HANDOFF_TRIGGERS = [
    "not helpful", "you're useless", "this is frustrating",
    "can't help me", "wrong answer", "give up",
]


def should_handoff(message: str, confidence: float) -> tuple[bool, str]:
    """
    Returns (should_handoff: bool, reason: str).
    """
    msg_lower = message.lower()

    # Mandatory triggers
    for trigger in MANDATORY_HANDOFF_TRIGGERS:
        if trigger in msg_lower:
            return True, f"sensitive_topic:{trigger}"

    # Low confidence
    if confidence < settings.human_handoff_threshold:
        return True, f"low_confidence:{confidence:.2f}"

    # Frustration signals
    frustration_count = sum(1 for t in SOFT_HANDOFF_TRIGGERS if t in msg_lower)
    if frustration_count >= 1:
        return True, "user_frustration"

    return False, ""


def log_handoff(
    db: Session,
    session_id: str,
    reason: str,
    conversation_history: list[dict],
    priority: str = "normal"
) -> HumanHandoffLog:
    """Save handoff to DB so HR team can review."""
    # Build summary from last 5 turns
    recent = conversation_history[-10:]
    summary_lines = [
        f"{turn['role'].upper()}: {turn['content'][:200]}"
        for turn in recent
    ]
    summary = "\n".join(summary_lines)

    log = HumanHandoffLog(
        session_id=session_id,
        reason=reason,
        conversation_summary=summary,
        priority=priority,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    logger.info(f"Human handoff logged: session={session_id}, reason={reason}, priority={priority}")

    # TODO: In production, send Slack/email notification here
    # await notify_hr_slack(log)

    return log


def get_handoff_response(reason: str) -> str:
    """Return a warm, appropriate user-facing message."""
    if "sensitive_topic" in reason:
        return (
            "This sounds like something that deserves personal attention. "
            "I've notified our HR team, and a recruiter will reach out to you within 1 business day. "
            "In the meantime, you can also email us at careers@techcorp.io."
        )
    elif "low_confidence" in reason:
        return (
            "I want to make sure you get the right answer on this — I'm connecting you with "
            "a member of our HR team who can help. Expect to hear from someone at "
            "careers@techcorp.io within 1 business day."
        )
    elif "user_frustration" in reason:
        return (
            "I'm sorry I haven't been as helpful as I should be. Let me bring in a real person. "
            "Our HR team will follow up via email within 1 business day. "
            "You can also reach us directly at careers@techcorp.io."
        )
    else:
        return (
            "I've escalated this to our HR team. You'll hear from someone at "
            "careers@techcorp.io within 1 business day."
        )
