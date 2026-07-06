from temporalio import activity

# ==========================================================
# STEP 1
# ==========================================================

@activity.defn
async def ask_job_activity():

    return {
        "type": "question",
        "step": "job",
        "message": "Which job are you applying for?"
    }


# ==========================================================
# STEP 2
# ==========================================================

@activity.defn
async def ask_name_activity():

    return {
        "type": "question",
        "step": "name",
        "message": "What is your full name?"
    }


# ==========================================================
# STEP 3
# ==========================================================

@activity.defn
async def ask_email_activity():

    return {
        "type": "question",
        "step": "email",
        "message": "What is your email address?"
    }


# ==========================================================
# STEP 4
# ==========================================================

@activity.defn
async def ask_experience_activity():

    return {
        "type": "question",
        "step": "experience",
        "message": "How many years of experience do you have?"
    }


# ==========================================================
# STEP 5
# ==========================================================

@activity.defn
async def ask_resume_activity():

    return {
        "type": "question",
        "step": "resume",
        "message": "Please upload your resume."
    }


# ==========================================================
# STEP 6
# ==========================================================

@activity.defn
async def ask_additional_info_activity():

    return {
        "type": "question",
        "step": "additional_info",
        "message": "Anything else you'd like HR to know?"
    }


# ==========================================================
# STEP 7
# ==========================================================

@activity.defn
async def create_application_activity(application_data: dict):
    import re
    from backend.db.database import SessionLocal, Job
    from backend.tools.apply_job_tool import submit_application

    job_str = application_data.get("job", "")
    job_id = None

    # Try to extract numbers from job_str (e.g. "Job ID: 2")
    match = re.search(r"\b\d+\b", job_str)
    db = SessionLocal()
    try:
        if match:
            potential_id = int(match.group(0))
            # Check if this job exists
            job = db.query(Job).filter(Job.id == potential_id).first()
            if job:
                job_id = job.id
        
        if not job_id:
            # Try to match by title
            job = db.query(Job).filter(Job.title.ilike(f"%{job_str}%")).first()
            if job:
                job_id = job.id
            else:
                # Just get the first open job as fallback
                job = db.query(Job).filter(Job.status == "open").first()
                if job:
                    job_id = job.id
    finally:
        db.close()

    # Convert experience to int
    exp_str = str(application_data.get("experience", "0"))
    try:
        # Extract first digit sequence
        exp_match = re.search(r"\d+", exp_str)
        experience_years = int(exp_match.group(0)) if exp_match else 0
    except Exception:
        experience_years = 0

    # Submit application to DB
    result = submit_application(
        job_id=job_id or 1,
        session_id=activity.info().workflow_id,
        candidate_name=application_data.get("name", "Unknown"),
        candidate_email=application_data.get("email", "unknown@example.com"),
        years_of_experience=experience_years,
        phone="",
        cover_letter=application_data.get("additional_info", ""),
    )

    print("\n==============================")
    print("APPLICATION RECEIVED & INSERTED")
    print("==============================")
    print(result)

    return result


# ==========================================================
# STEP 8
# ==========================================================

@activity.defn
async def application_completed_activity():

    return {
        "type": "message",
        "message":
        "Thank you. Your application has been submitted successfully. Our HR team will contact you soon."
    }