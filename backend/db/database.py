"""
database.py — SQLAlchemy ORM models + DB connection.
WHY: SQLite = zero infra, file-based, perfect for dev & small prod.
"""
from sqlalchemy import (
    create_engine, Column, Integer, String, Text,
    DateTime, JSON, Float, Enum as SAEnum
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime
from backend.config import get_settings

settings = get_settings()

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False}   # needed for SQLite + FastAPI
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# ─── ORM Models ───────────────────────────────────────────────────────────────

class Job(Base):
    __tablename__ = "jobs"
    id                = Column(Integer, primary_key=True, index=True)
    title             = Column(String(200), nullable=False)
    department        = Column(String(100))
    location          = Column(String(100))
    job_type          = Column(String(50))
    experience_years  = Column(Integer)
    salary_min        = Column(Integer)
    salary_max        = Column(Integer)
    description       = Column(Text)
    requirements      = Column(JSON)        # stored as JSON array
    nice_to_have      = Column(JSON, default=list)
    status            = Column(String(20), default="open")
    created_at        = Column(DateTime, default=datetime.utcnow)


class Application(Base):
    __tablename__ = "applications"
    id                   = Column(Integer, primary_key=True, index=True)
    job_id               = Column(Integer, nullable=False)
    session_id           = Column(String(100))
    candidate_name       = Column(String(200))
    candidate_email      = Column(String(200))
    phone                = Column(String(50), nullable=True)
    resume_text          = Column(Text, nullable=True)
    cover_letter         = Column(Text, nullable=True)
    years_of_experience  = Column(Integer, nullable=True)
    status               = Column(String(50), default="submitted")
    applied_at           = Column(DateTime, default=datetime.utcnow)


class ConversationMemory(Base):
    """Long-term memory: persists key facts from each session."""
    __tablename__ = "conversation_memory"
    id          = Column(Integer, primary_key=True, index=True)
    session_id  = Column(String(100), index=True)
    key         = Column(String(200))       # e.g. "candidate_name", "target_role"
    value       = Column(Text)
    updated_at  = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class HumanHandoffLog(Base):
    """Tracks all escalations to human HR."""
    __tablename__ = "human_handoff_log"
    id                   = Column(Integer, primary_key=True, index=True)
    session_id           = Column(String(100))
    reason               = Column(Text)
    conversation_summary = Column(Text)
    priority             = Column(String(20), default="normal")
    resolved             = Column(String(5), default="false")
    created_at           = Column(DateTime, default=datetime.utcnow)


# ─── Helpers ──────────────────────────────────────────────────────────────────

def create_tables():
    Base.metadata.create_all(bind=engine)


def get_db():
    """FastAPI dependency — yields a DB session, closes on exit."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
