"""
schemas.py — All Pydantic models for request/response validation.
WHY: Typed contracts between layers prevent silent bugs.
"""
from pydantic import BaseModel, EmailStr, field_validator
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


# ─── Enums ────────────────────────────────────────────────────────────────────

class Intent(str, Enum):
    RECRUITMENT     = "recruitment"       # Resume advice, interview prep
    COMPANY_QA      = "company_qa"        # Questions about the company
    JOB_SEARCH      = "job_search"        # Browse job openings
    JOB_APPLY       = "job_apply"         # Apply to a job
    GENERAL         = "general"           # Small talk / unclear
    OUT_OF_SCOPE    = "out_of_scope"      # Blocked by guardrails


class JobStatus(str, Enum):
    OPEN   = "open"
    CLOSED = "closed"
    DRAFT  = "draft"


class ApplicationStatus(str, Enum):
    SUBMITTED  = "submitted"
    REVIEWING  = "reviewing"
    INTERVIEW  = "interview"
    REJECTED   = "rejected"
    OFFERED    = "offered"


# ─── Chat ─────────────────────────────────────────────────────────────────────

class ChatMessage(BaseModel):
    session_id: str
    message: str
    user_name: Optional[str] = "Candidate"

    @field_validator("message")
    @classmethod
    def message_not_empty(cls, v):
        if not v.strip():
            raise ValueError("Message cannot be empty")
        return v.strip()


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    intent: Intent
    confidence: float
    tools_used: List[str] = []
    requires_human: bool = False
    sources: List[str] = []          # RAG sources used
    metadata: Dict[str, Any] = {}


# ─── Jobs ─────────────────────────────────────────────────────────────────────

class JobCreate(BaseModel):
    title: str
    department: str
    location: str
    job_type: str           # full-time, part-time, contract
    experience_years: int
    salary_min: int
    salary_max: int
    description: str
    requirements: List[str]
    nice_to_have: List[str] = []
    status: JobStatus = JobStatus.OPEN


class JobOut(JobCreate):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


# ─── Applications ─────────────────────────────────────────────────────────────

class ApplicationCreate(BaseModel):
    job_id: int
    session_id: str
    candidate_name: str
    candidate_email: str
    phone: Optional[str] = None
    resume_text: Optional[str] = None   # Pasted resume for now
    cover_letter: Optional[str] = None
    years_of_experience: Optional[int] = None


class ApplicationOut(ApplicationCreate):
    id: int
    status: ApplicationStatus
    applied_at: datetime

    class Config:
        from_attributes = True


# ─── Human Handoff ────────────────────────────────────────────────────────────

class HandoffRequest(BaseModel):
    session_id: str
    reason: str
    conversation_summary: str
    priority: str = "normal"   # low / normal / high
