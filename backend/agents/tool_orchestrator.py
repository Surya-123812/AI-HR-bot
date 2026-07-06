"""
tool_orchestrator.py — Harness Technique: TOOL ORCHESTRATION
WHY: The LLM shouldn't decide what tools to call (too slow, too error-prone).
     A rule-based orchestrator + optional LLM planning layer is more reliable.

STRATEGY:
- Intent → deterministic tool selection (fast, cheap)
- Tools run in parallel where possible
- Results aggregated into context for the final LLM call

TOOLS AVAILABLE:
| Tool             | When Used                           |
|------------------|-------------------------------------|
| job_search_tool  | JOB_SEARCH or JOB_APPLY intent      |
| faq_tool         | COMPANY_QA — check FAQ first        |
| rag_retriever    | COMPANY_QA — semantic search        |
| apply_job_tool   | JOB_APPLY — submit application      |
"""
import asyncio
from typing import Any
from backend.models.schemas import Intent
from backend.tools.job_search_tool import search_jobs
from backend.tools.apply_job_tool import submit_application, get_application_status
from backend.tools.faq_tool import lookup_faq
from backend.retriever.rag_retriever import retrieve_company_docs
from backend.utils.logger import get_logger

logger = get_logger(__name__)


class ToolResult:
    def __init__(self, tools_used: list[str], context: str, data: dict):
        self.tools_used = tools_used
        self.context = context   # Text injected into LLM prompt
        self.data = data         # Raw structured data for other uses


def orchestrate_tools(
    intent: Intent,
    message: str,
    session_memory: dict,
    application_state: dict | None = None,
) -> ToolResult:
    """
    Determine and run the right tools for this intent.
    Returns ToolResult with aggregated context.
    """
    tools_used = []
    context_parts = []
    data = {}

    # ── TARGET JOB DETAILS (ALWAYS LOAD IF ACTIVE) ────────────────────────────
    job_id = session_memory.get("job_id")
    target_job_loaded = False
    if job_id:
        from backend.retriever.rag_retriever import retrieve_job_by_id, format_jobs_for_context
        target_job = retrieve_job_by_id(int(job_id))
        if target_job:
            context_parts.append(f"TARGET JOB DETAILS:\n{format_jobs_for_context([target_job])}")
            data["target_job"] = target_job
            target_job_loaded = True
            logger.info(f"Automatically loaded target Job ID {job_id} into context.")

    # ── JOB SEARCH ────────────────────────────────────────────────────────────
    if intent in (Intent.JOB_SEARCH, Intent.JOB_APPLY):
        has_new_search_keyword = bool(_extract_keyword(message))
        
        if not target_job_loaded or (intent == Intent.JOB_SEARCH and has_new_search_keyword):
            # Extract keywords from the message
            keyword = _extract_keyword(message)
            result = search_jobs(keyword=keyword)
            tools_used.append("job_search_tool")
            data["jobs"] = result["jobs"]
            data["job_count"] = result["count"]
            context_parts.append(f"OPEN JOB LISTINGS:\n{result['formatted']}")
            logger.debug(f"job_search_tool -> {result['count']} jobs")
        else:
            tools_used.append("job_search_tool")
            data["jobs"] = [data["target_job"]]
            data["job_count"] = 1

    # ── COMPANY Q&A ───────────────────────────────────────────────────────────
    if intent == Intent.COMPANY_QA:
        # Try FAQ first (fast, no vector search needed)
        faq_result = lookup_faq(message)
        if faq_result:
            tools_used.append("faq_tool")
            data["faq"] = faq_result
            context_parts.append(f"FAQ ANSWER:\n{faq_result['answer']}")
            logger.debug("faq_tool hit — skipping RAG")
        else:
            # Fall through to RAG
            docs = retrieve_company_docs(message, top_k=3)
            tools_used.append("rag_retriever")
            data["retrieved_docs"] = docs
            if docs:
                context_parts.append("RETRIEVED COMPANY INFO:\n" + "\n\n".join(docs))
            logger.debug(f"rag_retriever -> {len(docs)} chunks")

    # ── RECRUITMENT ───────────────────────────────────────────────────────────
    if intent == Intent.RECRUITMENT:
        # For recruitment, retrieve hiring process + culture docs
        docs = retrieve_company_docs(message + " hiring process interview", top_k=2)
        if docs:
            tools_used.append("rag_retriever")
            context_parts.append("COMPANY HIRING CONTEXT:\n" + "\n".join(docs))

    # ── APPLICATION SUBMISSION ────────────────────────────────────────────────
    if intent == Intent.JOB_APPLY and application_state:
        state = application_state
        # Only submit if we have all required fields
        required = ["job_id", "candidate_name", "candidate_email"]
        if all(state.get(k) for k in required):
            app_result = submit_application(
                job_id=state["job_id"],
                session_id=state.get("session_id", ""),
                candidate_name=state["candidate_name"],
                candidate_email=state["candidate_email"],
                years_of_experience=state.get("years_of_experience", 0),
                phone=state.get("phone", ""),
                cover_letter=state.get("cover_letter", ""),
            )
            tools_used.append("apply_job_tool")
            data["application_result"] = app_result
            if app_result["success"]:
                context_parts.append(
                    f"APPLICATION SUBMITTED SUCCESSFULLY:\n"
                    f"Application ID: #{app_result['application_id']}\n"
                    f"Candidate: {app_result['candidate_name']}\n"
                    f"Job: {app_result['job_title']}\n"
                    f"Status: {app_result['status']}"
                )
            else:
                context_parts.append(f"APPLICATION ERROR: {app_result['error']}")

    aggregated_context = "\n\n".join(context_parts)
    logger.info(f"Orchestration complete. Tools used: {tools_used}")
    return ToolResult(tools_used=tools_used, context=aggregated_context, data=data)


def _extract_keyword(message: str) -> str:
    """Simple keyword extraction — pull tech/role terms from the message."""
    ROLE_KEYWORDS = [
        "python", "react", "frontend", "backend", "ml", "machine learning",
        "devops", "data", "product", "qa", "engineer", "developer", "manager",
        "analyst", "designer", "hr", "recruiter"
    ]
    msg_lower = message.lower()
    found = [kw for kw in ROLE_KEYWORDS if kw in msg_lower]
    return found[0] if found else ""
