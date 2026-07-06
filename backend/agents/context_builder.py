"""
context_builder.py — Harness Technique: CONTEXT ENGINEERING
WHY: The quality of an LLM response is directly proportional to context quality.
     This layer assembles the richest, most relevant prompt for each request.

WHAT IT DOES:
1. Pulls session memory (what we know about this user)
2. Pulls retrieved company docs (RAG results)
3. Pulls conversation history
4. Builds a tight, structured system prompt with all of the above
"""
from typing import List, Dict, Any, Optional
from backend.models.schemas import Intent
from backend.config import get_settings

settings = get_settings()

# ─── Per-intent system prompts ────────────────────────────────────────────────
# WHY separate prompts per intent: specialized prompts outperform generic ones.

INTENT_PROMPTS: Dict[Intent, str] = {
    Intent.RECRUITMENT: f"""You are an expert HR recruiter and career coach at {settings.company_name}.
Help candidates with:
- Resume reviews and improvement tips
- Interview preparation strategies  
- Salary negotiation advice
- Career path guidance

Be encouraging, specific, and actionable. Always reference {settings.company_name}'s hiring process when relevant.
Format advice clearly with bullet points where helpful. Keep responses under 300 words unless asked for detail.""",

    Intent.COMPANY_QA: f"""You are a knowledgeable HR representative at {settings.company_name}.
Answer questions about the company accurately using ONLY the provided context.
If you don't have information, say so honestly — never make up facts about the company.
Be warm, professional, and enthusiastic about the company culture.
Keep answers concise (under 200 words) unless the question requires detail.""",

    Intent.JOB_SEARCH: f"""You are a helpful job search assistant at {settings.company_name}.
Help candidates find the right job from our openings.
When presenting jobs:
- Highlight the most relevant details (title, location, salary, key requirements)
- Format as a readable list
- If they express interest in applying, encourage them to do so immediately and transition to the application process.
- Prompt them to start applying directly.""",

    Intent.JOB_APPLY: f"""You are an application assistant at {settings.company_name}.
    Guide candidates through the job application process.
    Once they confirm they want to apply, IMMEDIATELY ask them to provide:
    1. Their full name
    2. Their email address
    3. Their years of experience
    4. Their resume text (or details about their background)
    
    Make the process simple, direct, and welcoming. Do not take extra intermediate steps.
    Use only the provided job information. Do not modify salary, location, or experience.""",

    Intent.GENERAL: f"""You are a friendly HR assistant at {settings.company_name}.
Help candidates with any HR-related questions.
If the question is off-topic, gently redirect to HR and career topics.
Keep responses brief and warm.""",
}


def build_context(
    intent: Intent,
    message: str,
    session_memory: Dict[str, Any],
    retrieved_docs: List[str],
    conversation_history: List[Dict[str, str]],
    extra_context: Optional[str] = None,
) -> tuple[str, List[Dict[str, str]]]:
    """
    Returns (system_prompt, messages_list) ready to send to LLM.
    
    CONTEXT LAYERS (in priority order):
    1. Intent-specific system prompt  — tells the model its role
    2. Session memory                 — what we know about THIS user
    3. Retrieved documents            — RAG knowledge (company KB, jobs)
    4. Extra context                  — tool outputs, job details, etc.
    5. Conversation history           — last N turns
    6. Current user message           — the actual question
    """
    sections = [INTENT_PROMPTS.get(intent, INTENT_PROMPTS[Intent.GENERAL])]

    # ── Layer 2: Session memory ────────────────────────────────────────────────
    if session_memory:
        mem_lines = [f"- {k}: {v}" for k, v in session_memory.items() if v]
        if mem_lines:
            sections.append(
                "WHAT YOU KNOW ABOUT THIS CANDIDATE:\n" + "\n".join(mem_lines)
            )

    # ── Layer 3: Retrieved documents ──────────────────────────────────────────
    if retrieved_docs:
        docs_text = "\n\n---\n\n".join(retrieved_docs[:3])  # Top 3 only
        sections.append(f"RELEVANT COMPANY INFORMATION:\n{docs_text}")

    # ── Layer 4: Extra context (tool outputs) ─────────────────────────────────
    if extra_context:
        sections.append(f"ADDITIONAL CONTEXT:\n{extra_context}")

    # ── Layer 5: Instructions ─────────────────────────────────────────────────
    sections.append(
        "INSTRUCTIONS:\n"
        "- Be concise and helpful\n"
        "- Ground answers in the provided context\n"
        "- If unsure, say so and offer to connect them with a human recruiter\n"
        "- Never hallucinate salary numbers, deadlines, or policies not in context\n"
        "- Use only the provided job information. Do not modify salary, location, or experience."
    )

    system_prompt = "\n\n".join(sections)

    # ── Layer 6: Build messages list ──────────────────────────────────────────
    # Keep last 6 turns (3 exchanges) to stay within token limits
    messages = list(conversation_history[-6:])
    messages.append({"role": "user", "content": message})

    return system_prompt, messages
