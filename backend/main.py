"""
main.py — FastAPI entrypoint.

KEY FIXES:
1. /upload: uses pdfplumber (better than pypdf for text extraction) with pypdf fallback
2. /upload: validates file size (5MB max), validates extension before processing
3. /chat: never crashes — all exceptions return a friendly error response
4. Temporal routes: graceful 503 if Temporal is not running
5. Static file mount: only if frontend/ directory exists
"""
from fastapi import FastAPI, Depends, HTTPException, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
import os, shutil, uuid

from backend.config import get_settings
from backend.db.database import get_db, create_tables, Job, Application, HumanHandoffLog
from backend.db.seed_data import seed_jobs
from backend.retriever.vector_store import initialize_vector_store
from backend.agents.orchestrator import process_message
from backend.models.schemas import ChatMessage, ChatResponse, JobOut, ApplicationCreate, ApplicationOut
from backend.utils.logger import get_logger
from backend.temporal.chat_handler import TemporalChatHandler
from backend.temporal.client import TemporalClient, TemporalUnavailableError
from pydantic import BaseModel

settings = get_settings()
logger = get_logger(__name__)

chat_handler = TemporalChatHandler()
temporal_client = TemporalClient()

app = FastAPI(
    title="AI HR Agent",
    description="Harness Engineering — AI-powered HR assistant",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB


# ── Startup ───────────────────────────────────────────────────────────────────
@app.on_event("startup")
async def startup():
    logger.info("Starting HR Agent...")
    create_tables()
    seed_jobs()
    initialize_vector_store("./data/company_kb.txt")
    temporal_ok = await temporal_client.is_available()
    if temporal_ok:
        logger.info("Temporal server: connected ✅")
    else:
        logger.warning("Temporal server: NOT available — workflow features disabled ⚠️")
    logger.info("HR Agent ready ✅")


# ── Health ────────────────────────────────────────────────────────────────────
@app.get("/health")
async def health():
    temporal_ok = await temporal_client.is_available()
    return {
        "status": "ok",
        "company": settings.company_name,
        "temporal": "connected" if temporal_ok else "unavailable",
    }


# ── CHAT ──────────────────────────────────────────────────────────────────────
@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatMessage, db: Session = Depends(get_db)):
    """
    Main chat endpoint — NEVER crashes.
    Falls back to direct orchestrator if Temporal is unavailable.
    """
    try:
        return await chat_handler.handle(request, db)
    except Exception as e:
        logger.error(f"Chat error: {e}", exc_info=True)
        # Always return a friendly response — never a 500 error to the user
        return ChatResponse(
            session_id=request.session_id,
            reply=(
                "I ran into an unexpected issue. Could you rephrase your message? "
                "If the problem persists, our team is available at careers@techcorp.io"
            ),
            intent="general",
            confidence=0.0,
        )


# ── FILE UPLOAD ───────────────────────────────────────────────────────────────
@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    """
    Upload a resume file (PDF or TXT).
    
    FIX: Uses pdfplumber for reliable PDF text extraction.
         Falls back to pypdf if pdfplumber fails.
         Returns extracted text so frontend can send it to /chat as a workflow answer.
    """
    # Validate extension
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in (".pdf", ".txt"):
        raise HTTPException(
            status_code=400,
            detail="Only PDF and TXT files are supported."
        )

    # Read into memory first to check size (avoids saving huge files)
    contents = await file.read()
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size is {MAX_FILE_SIZE // (1024*1024)}MB."
        )

    # Save to disk
    safe_name = f"{uuid.uuid4().hex}_{file.filename}"
    file_path = os.path.join(UPLOAD_DIR, safe_name)
    with open(file_path, "wb") as f:
        f.write(contents)

    extracted_text = ""

    if ext == ".txt":
        try:
            extracted_text = contents.decode("utf-8", errors="replace")
        except Exception as e:
            logger.error(f"TXT read error: {e}")
            extracted_text = f"[Could not read text file: {file.filename}]"

    elif ext == ".pdf":
        # ── Try pdfplumber first (best text extraction) ────────────────────
        try:
            import pdfplumber
            with pdfplumber.open(file_path) as pdf:
                pages = []
                for page in pdf.pages:
                    text = page.extract_text()
                    if text:
                        pages.append(text.strip())
            extracted_text = "\n\n".join(pages)
            logger.info(f"pdfplumber extracted {len(extracted_text)} chars from {file.filename}")
        except Exception as e:
            logger.warning(f"pdfplumber failed: {e} — trying pypdf")
            extracted_text = ""

        # ── Fallback: pypdf ────────────────────────────────────────────────
        if not extracted_text:
            try:
                from pypdf import PdfReader
                reader = PdfReader(file_path)
                pages = []
                for page in reader.pages:
                    text = page.extract_text()
                    if text:
                        pages.append(text.strip())
                extracted_text = "\n\n".join(pages)
                logger.info(f"pypdf extracted {len(extracted_text)} chars from {file.filename}")
            except Exception as e:
                logger.error(f"pypdf also failed: {e}")
                extracted_text = ""

        # ── Both failed ────────────────────────────────────────────────────
        if not extracted_text.strip():
            extracted_text = (
                f"[Resume file '{file.filename}' uploaded successfully. "
                "The file appears to be a scanned/image-based PDF. "
                "Please paste your resume text in the chat for best results.]"
            )
            logger.warning(f"Could not extract text from {file.filename} — likely scanned PDF")

    return {
        "filename": file.filename,
        "path": file_path,
        "text": extracted_text,
        "char_count": len(extracted_text),
    }


# ── JOBS ──────────────────────────────────────────────────────────────────────
@app.get("/jobs", response_model=list[JobOut])
def list_jobs(department: str = "", location: str = "", db: Session = Depends(get_db)):
    q = db.query(Job).filter(Job.status == "open")
    if department:
        q = q.filter(Job.department.ilike(f"%{department}%"))
    if location:
        q = q.filter(Job.location.ilike(f"%{location}%"))
    return q.all()


@app.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: int, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


# ── APPLICATIONS ──────────────────────────────────────────────────────────────
@app.post("/apply", response_model=ApplicationOut)
def apply_to_job(request: ApplicationCreate, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == request.job_id, Job.status == "open").first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found or closed")
    existing = db.query(Application).filter(
        Application.job_id == request.job_id,
        Application.candidate_email == request.candidate_email
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Already applied to this job")
    app_obj = Application(**request.model_dump())
    db.add(app_obj)
    db.commit()
    db.refresh(app_obj)
    return app_obj


@app.get("/applications/{application_id}", response_model=ApplicationOut)
def get_application(application_id: int, db: Session = Depends(get_db)):
    app_obj = db.query(Application).filter(Application.id == application_id).first()
    if not app_obj:
        raise HTTPException(status_code=404, detail="Application not found")
    return app_obj


# ── ADMIN ─────────────────────────────────────────────────────────────────────
@app.get("/admin/handoffs")
def list_handoffs(resolved: bool = False, db: Session = Depends(get_db)):
    q = db.query(HumanHandoffLog).filter(
        HumanHandoffLog.resolved == str(resolved).lower()
    )
    return q.order_by(HumanHandoffLog.created_at.desc()).all()


@app.patch("/admin/handoffs/{handoff_id}/resolve")
def resolve_handoff(handoff_id: int, db: Session = Depends(get_db)):
    h = db.query(HumanHandoffLog).filter(HumanHandoffLog.id == handoff_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Not found")
    h.resolved = "true"
    db.commit()
    return {"resolved": True, "id": handoff_id}


# ── TEMPORAL WORKFLOW ROUTES ───────────────────────────────────────────────────
class StartWorkflowRequest(BaseModel):
    workflow_id: str | None = None

class SubmitJobRequest(BaseModel):
    workflow_id: str
    job_name: str

class SubmitResumeRequest(BaseModel):
    workflow_id: str
    resume_path: str


@app.post("/workflow/start")
async def start_workflow(request: StartWorkflowRequest):
    try:
        wid = request.workflow_id or str(uuid.uuid4())
        await temporal_client.start_workflow(wid)
        return {"status": "started", "workflow_id": wid}
    except TemporalUnavailableError as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.post("/workflow/job")
async def submit_job(request: SubmitJobRequest):
    try:
        await temporal_client.submit_job(request.workflow_id, request.job_name)
        return {"status": "job_received"}
    except TemporalUnavailableError as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.post("/workflow/resume")
async def submit_resume(request: SubmitResumeRequest):
    try:
        await temporal_client.submit_resume(request.workflow_id, request.resume_path)
        return {"status": "resume_received"}
    except TemporalUnavailableError as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.get("/workflow/result/{workflow_id}")
async def workflow_result(workflow_id: str):
    try:
        result = await temporal_client.get_result(workflow_id)
        return result
    except TemporalUnavailableError as e:
        raise HTTPException(status_code=503, detail=str(e))


# ── STATIC FILES (frontend) ───────────────────────────────────────────────────
# Mount LAST so API routes take priority
if os.path.isdir("frontend"):
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory="frontend", html=True), name="static")
