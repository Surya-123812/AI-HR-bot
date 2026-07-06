"""
long_term_memory.py — Harness Technique: MEMORY (Long-term)
WHY: Session memory dies when the server restarts. Important facts about
     returning candidates (name, target role, application history) persist here.

USE CASE: If a candidate returns next week, we remember they applied to
          "Senior Python Engineer" last time and personalize the interaction.
"""
from sqlalchemy.orm import Session
from backend.db.database import ConversationMemory
from backend.utils.logger import get_logger
from datetime import datetime

logger = get_logger(__name__)


def save_fact(db: Session, session_id: str, key: str, value: str):
    """Upsert a long-term fact for a session."""
    try:
        existing = (
            db.query(ConversationMemory)
            .filter_by(session_id=session_id, key=key)
            .first()
        )
        if existing:
            existing.value = value
            existing.updated_at = datetime.utcnow()
        else:
            db.add(ConversationMemory(
                session_id=session_id, key=key, value=value
            ))
        db.commit()
    except Exception as e:
        logger.error(f"Long-term memory save failed: {e}")
        db.rollback()


def load_facts(db: Session, session_id: str) -> dict[str, str]:
    """Load all long-term facts for a returning user."""
    try:
        rows = db.query(ConversationMemory).filter_by(session_id=session_id).all()
        return {row.key: row.value for row in rows}
    except Exception as e:
        logger.error(f"Long-term memory load failed: {e}")
        return {}


def extract_and_save_facts(
    db: Session, session_id: str, message: str, response: str
):
    """
    Simple rule-based fact extraction from the conversation.
    WHY: Avoids extra LLM call; rules cover the common cases.
    Can be upgraded to LLM-based NER extraction later.
    """
    import re
    from backend.memory.session_memory import set_fact

    # Extract name if mentioned
    name_match = re.search(
        r"(?:my name is|i am|i'm|call me)\s+([A-Z][a-z]+(?:\s[A-Z][a-z]+)?)",
        message, re.IGNORECASE
    )
    if name_match:
        val = name_match.group(1)
        save_fact(db, session_id, "candidate_name", val)
        set_fact(session_id, "candidate_name", val)

    # Extract email if mentioned
    email_match = re.search(
        r"\b([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})\b",
        message
    )
    if email_match:
        val = email_match.group(1)
        save_fact(db, session_id, "candidate_email", val)
        set_fact(session_id, "candidate_email", val)

    # Extract years of experience
    exp_match = re.search(
        r"(\d+)\s*(?:\+\s*)?years?\s*(?:of\s*)?experience",
        message, re.IGNORECASE
    )
    if exp_match:
        val = exp_match.group(1)
        save_fact(db, session_id, "years_of_experience", val)
        set_fact(session_id, "years_of_experience", val)

    # Extract target role
    role_match = re.search(
        r"(?:applying for|interested in|looking for).*?([\w\s]+(?:engineer|developer|manager|analyst|designer))",
        message, re.IGNORECASE
    )
    if role_match:
        val = role_match.group(1).strip()
        save_fact(db, session_id, "target_role", val)
        set_fact(session_id, "target_role", val)
