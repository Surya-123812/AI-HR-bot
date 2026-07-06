# HR Agent — All Fixes Applied

## Files Changed (6 files)

| File | What Changed | Why |
|---|---|---|
| `requirements.txt` | Added `pypdf`, `pdfplumber`, `temporalio` | These were missing — PDF extraction crashed silently |
| `main.py` | `/upload` uses pdfplumber+pypdf fallback; `/chat` never returns 500; Temporal routes return 503 if server is down | Backend was crashing on any Temporal error |
| `chat_handler.py` | `is_available()` health check before any Temporal call; resume prefix stripping; edge cases handled | Bot crashed whenever Temporal was unreachable |
| `client.py` | `TemporalUnavailableError` class; `is_available()` method; all methods wrapped in try/except | Raw exceptions were propagating to the user |
| `orchestrator.py` | `[RESUME_TEXT]` prefix stripped before intent classification; resume returns early with `__resume_ack__` | Resume text was being classified as RECRUITMENT advice |
| `index.html` | Auto-detects API port; `[RESUME_TEXT]` prefix added before sending; drag-and-drop upload; health indicator shows Temporal status; friendly errors instead of crashes | Hard-coded `localhost:8000` was failing; PDF was sent as raw text to LLM |

## Root Cause of Each Bug

### Bug 1: PDF "please paste your text" error
**Cause:** `pypdf` was not in `requirements.txt` → install failed silently →
`except Exception` block returned `"Error extracting text from PDF: resume.pdf"` →
that string got sent to `/chat` as the "resume text" →
LLM saw nonsense text and asked user to paste manually.

**Fix:** `pdfplumber` (better) + `pypdf` fallback in `/upload`. If both fail (scanned PDF),
returns a clear message asking user to paste, not a silent broken string.

### Bug 2: Backend crash / "Could not reach backend" loop  
**Cause:** `chat_handler.py` called `temporal_client.connect()` on every message.
If Temporal server isn't running, this throws a raw exception that propagates
through `/chat` → FastAPI returns HTTP 500 → frontend shows "Could not reach backend" → repeats infinitely.

**Fix:** `is_available()` health check at start of every `handle()` call.
If Temporal is down → fall back to `process_message()` directly.
`/chat` endpoint catches ALL exceptions and returns a friendly message (never 500).

### Bug 3: Resume text classified as RECRUITMENT
**Cause:** When resume was uploaded, extracted text (e.g. "5 years Python experience, built APIs...")
was sent directly to `/chat`. The intent classifier saw keywords like "Python", "experience" → classified
as `RECRUITMENT` → triggered the recruitment agent instead of continuing the application workflow.

**Fix:** Frontend prefixes resume text with `[RESUME_TEXT]`. Orchestrator detects this prefix,
strips it, sets `intent = JOB_APPLY` directly (bypasses classifier), stores resume in session,
returns `__resume_ack__` sentinel. `chat_handler` submits the text to Temporal workflow as the
answer to the `resume` step.

### Bug 4: Temporal workflow stuck after interruption
**Cause:** When user asked a side question mid-application, `chat_handler` answered it but
didn't always re-ask the current step clearly.

**Fix:** Interruption handler always appends the current step question after the answer,
with a visual separator. Resume uploads are explicitly excluded from interruption detection.

## Flow Diagram (Fixed)

```
User sends message
        │
        ▼
[RESUME_TEXT] prefix? ──YES──► Strip prefix → intent=JOB_APPLY → store in session
        │                       → submit to Temporal → next step question
        NO
        │
        ▼
Temporal available? ──NO──► process_message() directly (graceful degradation)
        │
        YES
        │
        ▼
Active workflow? ──NO──► process_message() → if JOB_APPLY → start workflow
        │
        YES
        │
        ▼
Is interruption? ──YES──► Answer question + "Let's continue: [current step]"
        │
        NO
        │
        ▼
submit_answer() to Temporal → get next step → ask next question
```

## Install & Run

```bash
# 1. Install updated deps
pip install -r requirements.txt

# 2. Start Temporal (optional — bot works without it via fallback)
#    Install: https://docs.temporal.io/cli
temporal server start-dev

# 3. Start worker (only needed if Temporal is running)
python -m backend.temporal.worker

# 4. Start backend
uvicorn backend.main:app --reload --port 8000

# 5. Open frontend
#    Visit: http://localhost:8000
#    Or open frontend/index.html directly in browser
```

## Test Cases

### Best case (Temporal running, happy path)
1. Click "Apply via Chat" on a job card
2. Provide name → email → experience → upload PDF resume → additional info → submitted ✅

### Interruption case
1. Mid-application, ask "What are the company benefits?"
2. Bot answers the question, then: "Let's continue your application. What is your email?"
3. Provide email → flow continues ✅

### Worst case (Temporal down)
1. Everything still works via direct orchestrator
2. Health indicator (dot in header) turns orange to signal Temporal is unavailable
3. Job search, company Q&A, recruitment advice all work normally ✅

### Scanned PDF resume
1. Upload a scanned/image PDF
2. Bot says: "The file appears to be image-based. Please paste your resume text below."
3. User pastes → workflow continues ✅
