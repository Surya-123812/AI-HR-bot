"""
job_search_tool.py — Tool: Search open job listings.
WHY: Structured DB query is more reliable than asking the LLM to recall jobs.
     The LLM orchestrates WHEN to call this; this tool does the actual lookup.
"""
from backend.retriever.rag_retriever import retrieve_jobs, format_jobs_for_context
from backend.utils.logger import get_logger

logger = get_logger(__name__)


def search_jobs(
    keyword: str = "",
    department: str = "",
    location: str = "",
    max_experience: int = 99
) -> dict:
    """
    Search jobs by keyword/department/location.
    Returns dict with jobs list + formatted text for LLM context.
    """
    filters = {}
    if department:
        filters["department"] = department
    if location:
        filters["location"] = location
    if max_experience < 99:
        filters["experience_years"] = max_experience

    jobs = retrieve_jobs(filters)

    # Client-side keyword filter (title/description)
    if keyword:
        kw_lower = keyword.lower()
        jobs = [
            j for j in jobs
            if kw_lower in j["title"].lower()
            or kw_lower in j["description"].lower()
            or kw_lower in j["department"].lower()
        ]

    logger.info(f"Job search: keyword='{keyword}', results={len(jobs)}")
    return {
        "count": len(jobs),
        "jobs": jobs,
        "formatted": format_jobs_for_context(jobs),
        "tool": "job_search_tool",
    }
