"""
faq_tool.py — Tool: Structured FAQ lookup for common questions.
WHY: For very common questions (leave policy, benefits) a fast keyword
     lookup is more reliable and cheaper than RAG + LLM generation.
     Use RAG for nuanced questions; FAQ for known direct answers.
"""

FAQ_DATABASE = {
    "leave_policy": {
        "triggers": ["leave policy", "how many leaves", "annual leave", "sick leave", "pto"],
        "answer": (
            "**Leave Policy at TechCorp:**\n"
            "- Annual Leave: 18 days/year\n"
            "- Sick Leave: 12 days/year (no carry-forward limit)\n"
            "- Public Holidays: 14 days (flexible — can swap for personal observances)\n"
            "- Parental Leave: 6 months primary / 3 months secondary caregiver\n"
            "- We operate an Unlimited PTO philosophy — the above are minimums. Team agreement required."
        ),
    },
    "salary_bands": {
        "triggers": ["salary band", "compensation", "pay scale", "how much do you pay"],
        "answer": (
            "We pay at the **75th percentile of market** using Levels.fyi data. "
            "Salary bands are public internally. Performance reviews are bi-annual (March & September). "
            "Bonuses range 5–20% of CTC based on individual and company performance."
        ),
    },
    "hiring_process": {
        "triggers": ["hiring process", "recruitment process", "interview stages", "how many rounds"],
        "answer": (
            "**Our Hiring Process (5 steps):**\n"
            "1. Resume screening — 2-3 business days\n"
            "2. Recruiter intro call — 30 minutes\n"
            "3. Technical / role-specific assessment — take-home, ~2-3 hours\n"
            "4. Technical interview with hiring manager — 1 hour\n"
            "5. Culture fit interview — 45 minutes\n\n"
            "Offer within 5 business days of the final interview."
        ),
    },
    "remote_work": {
        "triggers": ["remote work", "work from home", "wfh", "remote policy", "can i work remotely"],
        "answer": (
            "**Remote Work at TechCorp:**\n"
            "- Engineering and Product: fully remote-optional\n"
            "- Sales and Customer Success: prefer Hyderabad/Bangalore proximity\n"
            "- Remote employees get a ₹30,000 one-time home office setup allowance\n"
            "- Quarterly in-person off-sites for remote team members"
        ),
    },
    "benefits": {
        "triggers": ["benefits", "perks", "health insurance", "stock options", "esop", "learning budget"],
        "answer": (
            "**Benefits at TechCorp:**\n"
            "- Health Insurance: Full family coverage (medical, dental, vision)\n"
            "- Stock Options: All full-time employees receive ESOP\n"
            "- Learning Budget: ₹50,000/year (courses, books, conferences)\n"
            "- Home Office: ₹30,000 one-time setup (remote employees)\n"
            "- Parental Leave: 6 months primary, 3 months secondary\n"
            "- Wellness: ₹1,500/month gym/wellness reimbursement"
        ),
    },
}


def lookup_faq(query: str) -> dict | None:
    """
    Returns an FAQ answer if the query matches a known topic, else None.
    None = fall through to RAG / LLM.
    """
    query_lower = query.lower()
    for topic, data in FAQ_DATABASE.items():
        if any(trigger in query_lower for trigger in data["triggers"]):
            return {
                "found": True,
                "topic": topic,
                "answer": data["answer"],
                "tool": "faq_tool",
            }
    return None
