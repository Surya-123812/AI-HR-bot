"""
session_memory.py — Harness Technique: MEMORY (Short-term)
WHY: LLMs are stateless. We maintain conversation continuity here.
     Short-term = in-memory dict, lives only for the process lifetime.
     Long-term = SQLite (long_term_memory.py) for persistence.

WHAT IS STORED:
- Conversation history (user/assistant turns)
- Extracted facts: candidate name, target role, experience level
- Application state: which job they're applying for, step in flow
"""
from typing import Dict, Any, List
from datetime import datetime

# Global session store: { session_id: SessionData }
_sessions: Dict[str, Dict[str, Any]] = {}


def get_session(session_id: str) -> Dict[str, Any]:
    """Get or create a session."""
    if session_id not in _sessions:
        _sessions[session_id] = {
            "session_id": session_id,
            "created_at": datetime.utcnow().isoformat(),
            "history": [],          # List of {role, content} dicts
            "facts": {},            # Extracted user facts
            "application_state": None,  # Tracks multi-step apply flow
            "last_intent": None,
        }
    return _sessions[session_id]


def add_turn(session_id: str, role: str, content: str):
    """Append a message turn to conversation history."""
    session = get_session(session_id)
    session["history"].append({
        "role": role,
        "content": content,
        "timestamp": datetime.utcnow().isoformat(),
    })
    # Keep only last 20 turns to prevent unbounded growth
    session["history"] = session["history"][-20:]


def get_history(session_id: str) -> List[Dict[str, str]]:
    """Return history in LLM-ready format (role + content only)."""
    session = get_session(session_id)
    return [
        {"role": turn["role"], "content": turn["content"]}
        for turn in session["history"][:-1]  # exclude current message
    ]


def set_fact(session_id: str, key: str, value: Any):
    """Store an extracted fact about the candidate."""
    session = get_session(session_id)
    session["facts"][key] = value


def get_facts(session_id: str) -> Dict[str, Any]:
    """Get all known facts about this candidate."""
    return get_session(session_id).get("facts", {})


def set_application_state(session_id: str, state: Dict[str, Any] | None):
    """Track state in multi-step application flow."""
    get_session(session_id)["application_state"] = state


def get_application_state(session_id: str) -> Dict[str, Any] | None:
    return get_session(session_id).get("application_state")


def set_last_intent(session_id: str, intent: str):
    get_session(session_id)["last_intent"] = intent


def get_last_intent(session_id: str) -> str | None:
    return get_session(session_id).get("last_intent")


def clear_session(session_id: str):
    """Reset a session (useful for testing)."""
    _sessions.pop(session_id, None)
