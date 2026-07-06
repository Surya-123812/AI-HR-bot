"""
rag_retriever.py — Harness Technique: RETRIEVAL (RAG pipeline)
WHY: Grounds LLM answers in real company data instead of hallucinations.

TWO RETRIEVAL PATHS:
1. Vector search (FAISS) → Company KB (culture, benefits, policies)
2. Structured query (SQLite) → Live job listings (titles, salaries, requirements)

The context_builder then injects retrieved docs into the prompt.
"""
from backend.retriever.vector_store import get_vector_store
from backend.db.database import SessionLocal, Job
from backend.utils.logger import get_logger

logger = get_logger(__name__)


def retrieve_company_docs(query: str, top_k: int = 3) -> list[str]:
    """Semantic search over the company knowledge base."""
    store = get_vector_store()
    results = store.search(query, top_k=top_k)
    logger.debug(f"RAG retrieved {len(results)} chunks for: '{query[:50]}'")
    return results


def retrieve_jobs(filters: dict | None = None) -> list[dict]:
    """
    Retrieve open jobs from SQLite.
    filters: optional dict like {"department": "Engineering", "location": "Remote"}
    """
    db = SessionLocal()
    try:
        q = db.query(Job).filter(Job.status == "open")
        if filters:
            if "department" in filters:
                q = q.filter(Job.department.ilike(f"%{filters['department']}%"))
            if "location" in filters:
                q = q.filter(Job.location.ilike(f"%{filters['location']}%"))
            if "experience_years" in filters:
                q = q.filter(Job.experience_years <= filters["experience_years"])
        jobs = q.all()
        return [_job_to_dict(j) for j in jobs]
    finally:
        db.close()


def retrieve_job_by_id(job_id: int) -> dict | None:
    db = SessionLocal()
    try:
        job = db.query(Job).filter(Job.id == job_id).first()
        return _job_to_dict(job) if job else None
    finally:
        db.close()


def _job_to_dict(job: Job) -> dict:
    return {
        "id": job.id,
        "title": job.title,
        "department": job.department,
        "location": job.location,
        "job_type": job.job_type,
        "experience_years": job.experience_years,
        "salary_min": job.salary_min,
        "salary_max": job.salary_max,
        "description": job.description,
        "requirements": job.requirements or [],
        "nice_to_have": job.nice_to_have or [],
    }


def format_jobs_for_context(jobs: list[dict]) -> str:
    """Format jobs list as readable text for the LLM context."""
    if not jobs:
        return "No open positions found matching your criteria."
    lines = []
    for j in jobs:
        salary = f"₹{j['salary_min']//100000}L – ₹{j['salary_max']//100000}L"
        lines.append(
            f"[Job ID: {j['id']}] {j['title']} | {j['department']} | "
            f"{j['location']} | {j['experience_years']}+ yrs | {salary}\n"
            f"  Requirements: {', '.join(j['requirements'][:3])}..."
        )
    return "\n\n".join(lines)
