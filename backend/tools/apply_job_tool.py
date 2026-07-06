"""
apply_job_tool.py — Tool: Submit a job application.
WHY: Writes to DB with proper validation. LLM triggers this after
     collecting all required information from the candidate.
"""
from backend.db.database import SessionLocal, Application, Job
from backend.utils.logger import get_logger

logger = get_logger(__name__)


def submit_application(
    job_id: int,
    session_id: str,
    candidate_name: str,
    candidate_email: str,
    years_of_experience: int = 0,
    phone: str = "",
    cover_letter: str = "",
) -> dict:
    """
    Validates job exists and is open, then creates an Application record.
    Returns success/failure dict.
    """
    db = SessionLocal()
    try:
        # Validate job
        job = db.query(Job).filter(Job.id == job_id, Job.status == "open").first()
        if not job:
            return {
                "success": False,
                "error": f"Job ID {job_id} not found or no longer accepting applications.",
                "tool": "apply_job_tool",
            }

        # Check duplicate application
        existing = db.query(Application).filter(
            Application.job_id == job_id,
            Application.candidate_email == candidate_email
        ).first()
        if existing:
            return {
                "success": False,
                "error": f"You've already applied to {job.title} (Application #{existing.id}).",
                "tool": "apply_job_tool",
            }

        # Create application
        app = Application(
            job_id=job_id,
            session_id=session_id,
            candidate_name=candidate_name,
            candidate_email=candidate_email,
            phone=phone or None,
            cover_letter=cover_letter or None,
            years_of_experience=years_of_experience,
            status="submitted",
        )
        db.add(app)
        db.commit()
        db.refresh(app)

        logger.info(f"Application submitted: #{app.id} — {candidate_name} -> {job.title}")
        return {
            "success": True,
            "application_id": app.id,
            "job_title": job.title,
            "candidate_name": candidate_name,
            "candidate_email": candidate_email,
            "status": "submitted",
            "tool": "apply_job_tool",
        }

    except Exception as e:
        db.rollback()
        logger.error(f"Application submission error: {e}")
        return {
            "success": False,
            "error": "Something went wrong. Please try again or email careers@techcorp.io.",
            "tool": "apply_job_tool",
        }
    finally:
        db.close()


def get_application_status(application_id: int) -> dict:
    db = SessionLocal()
    try:
        app = db.query(Application).filter(Application.id == application_id).first()
        if not app:
            return {"found": False, "error": f"Application #{application_id} not found"}
        return {
            "found": True,
            "application_id": app.id,
            "job_id": app.job_id,
            "status": app.status,
            "applied_at": app.applied_at.isoformat(),
        }
    finally:
        db.close()
