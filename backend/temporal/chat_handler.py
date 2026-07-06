"""
chat_handler.py — Temporal-aware chat handler.

KEY FIXES:
1. Temporal availability checked ONCE at start — if down, falls back to direct orchestrator
2. Resume step: message tagged with [RESUME_TEXT] prefix so intent classifier
   never misclassifies it as RECRUITMENT — it's always treated as a workflow answer
3. Interruption flow: any non-application question is answered, then flow resumes
4. All Temporal calls wrapped — any failure falls back to orchestrator gracefully
5. Workflow restart: if user says "apply for X" mid-workflow, old workflow is cancelled cleanly
"""
from backend.temporal.client import TemporalClient, TemporalUnavailableError
from backend.temporal.workflow_manager import workflow_manager
from backend.models.schemas import ChatResponse, Intent
from backend.agents.orchestrator import process_message
from backend.memory.session_memory import add_turn, get_history, get_facts
from backend.utils.logger import get_logger
import re

logger = get_logger(__name__)

temporal_client = TemporalClient()

# Prefix we inject when sending resume text so intent classifier ignores it
RESUME_SIGNAL = "[RESUME_TEXT]"


class TemporalChatHandler:

    async def handle(self, request, db):
        session_id = request.session_id
        message = request.message

        # ── Check if Temporal is available ────────────────────────────────────
        # Do this ONCE. If it's down, entire session uses direct orchestrator.
        temporal_available = await temporal_client.is_available()

        if not temporal_available:
            logger.warning("Temporal unavailable — using direct orchestrator")
            return await process_message(request, db)

        # ── Human handoff check (before workflow logic) ───────────────────────
        from backend.agents.intent_classifier import classify_intent
        from backend.agents.human_handoff import should_handoff, log_handoff, get_handoff_response

        intent, confidence = classify_intent(message)
        needs_handoff, handoff_reason = should_handoff(message, confidence)

        if needs_handoff:
            logger.info(f"Human handoff triggered: {handoff_reason}")
            history = get_history(session_id)
            log_handoff(db, session_id, handoff_reason,
                        history + [{"role": "user", "content": message}])
            reply = get_handoff_response(handoff_reason)
            add_turn(session_id, "assistant", reply)
            # Mark any active workflow as done so user isn't stuck
            if workflow_manager.has_active_workflow(session_id):
                workflow_manager.complete_workflow(session_id)
            return ChatResponse(
                session_id=session_id, reply=reply,
                intent=intent, confidence=confidence, requires_human=True,
            )

        # ── Resume signal handling ─────────────────────────────────────────────
        # If message starts with RESUME_SIGNAL, strip it and treat purely as
        # a workflow answer — never send to LLM for intent classification
        is_resume_upload = message.startswith(RESUME_SIGNAL)
        if is_resume_upload:
            message = message[len(RESUME_SIGNAL):].strip()
            # Don't reconstruct request — just update local variables.
            # Resume uploads bypass process_message entirely (see below).
            intent = Intent.JOB_APPLY
            confidence = 0.99

        # ── No active workflow ─────────────────────────────────────────────────
        workflow = workflow_manager.get_workflow(session_id)

        if workflow is None or not workflow.active:
            # Resume upload with no active workflow — ask them to start an application first
            if is_resume_upload:
                reply = "Please start by clicking 'Apply via Chat' on a job, or tell me which role you'd like to apply for."
                add_turn(session_id, "assistant", reply)
                return ChatResponse(
                    session_id=session_id, reply=reply,
                    intent=Intent.JOB_APPLY, confidence=0.8,
                )

            # Let orchestrator process normally
            response = await process_message(request, db)

            if response.intent == Intent.JOB_APPLY:
                # User wants to apply — start Temporal workflow
                workflow_id = session_id
                facts = get_facts(session_id)
                job_id = facts.get("job_id")

                if not job_id:
                    m = re.search(
                        r"\b(?:job|id|position|role|post)\b\s*(?:id|#|number)?\s*[:#=]?\s*(\d+)",
                        message, re.IGNORECASE
                    )
                    if m:
                        job_id = int(m.group(1))

                job_title = None
                if job_id:
                    from backend.db.database import Job
                    job = db.query(Job).filter(Job.id == int(job_id)).first()
                    job_title = job.title if job else None

                try:
                    await temporal_client.start_workflow(workflow_id, initial_job=job_title)
                    workflow_manager.create_workflow(session_id, workflow_id)

                    step = await temporal_client.get_current_step(workflow_id)
                    # If we already injected the job, skip to name
                    if job_title and step == "job":
                        step = "name"

                except TemporalUnavailableError as e:
                    logger.error(f"Could not start workflow: {e}")
                    return response  # Fall back to orchestrator response

                reply = self._get_question(step)
                add_turn(session_id, "assistant", reply)
                return ChatResponse(
                    session_id=session_id, reply=reply,
                    intent=response.intent, confidence=response.confidence,
                    metadata={"step": step},
                )

            return response

        # ── Active workflow ────────────────────────────────────────────────────
        try:
            current_step = await temporal_client.get_current_step(workflow.workflow_id)
        except TemporalUnavailableError:
            # Temporal went down mid-session — gracefully complete and continue
            logger.error("Temporal lost mid-session — completing workflow gracefully")
            workflow_manager.complete_workflow(session_id)
            return await process_message(request, db)
        except Exception as e:
            logger.warning(f"get_current_step error: {e}")
            current_step = "completed"

        # Workflow already finished
        if not current_step or current_step == "completed":
            workflow_manager.complete_workflow(session_id)
            reply = "✅ Your application has been submitted successfully! Our HR team will reach out soon."
            add_turn(session_id, "assistant", reply)
            return ChatResponse(
                session_id=session_id, reply=reply,
                intent=Intent.JOB_APPLY, confidence=1.0,
                metadata={"step": "completed"},
            )

        # User wants to apply for a DIFFERENT job mid-workflow — restart
        if intent == Intent.JOB_APPLY and current_step not in ("job", "name") and not is_resume_upload:
            logger.info(f"User restarting workflow at step {current_step}")
            workflow_manager.complete_workflow(session_id)
            # Recurse — now no active workflow exists
            return await self.handle(request, db)

        # ── INTERRUPTION DETECTION ────────────────────────────────────────────
        # Resume uploads: ALWAYS treat as a direct workflow answer, never an interruption.
        # Questions (COMPANY_QA, RECRUITMENT, JOB_SEARCH): always an interruption.
        is_query = intent in (Intent.COMPANY_QA, Intent.RECRUITMENT, Intent.JOB_SEARCH)
        
        # At the resume step, a resume upload is always the right answer
        if is_resume_upload and current_step == "resume":
            is_query = False
        
        is_likely_answer = is_resume_upload or self._is_likely_answer(current_step, message)

        if is_query or (not is_likely_answer and intent not in (Intent.JOB_APPLY, Intent.GENERAL)):
            # Answer the side question, then resume the flow
            interruption = await process_message(request, db)
            separator = "\n\n" + "─" * 36 + "\n\n"
            resume_prompt = f"Let's continue your application.\n\n{self._get_question(current_step)}"
            reply = f"{interruption.reply}{separator}{resume_prompt}"
            # Don't add_turn here — process_message already did
            return ChatResponse(
                session_id=session_id, reply=reply,
                intent=interruption.intent, confidence=interruption.confidence,
                metadata={"step": current_step},
            )

        # ── NORMAL WORKFLOW ANSWER ────────────────────────────────────────────
        add_turn(session_id, "user", message)

        try:
            await temporal_client.submit_answer(workflow.workflow_id, message)
        except TemporalUnavailableError as e:
            logger.error(f"submit_answer failed: {e}")
            workflow_manager.complete_workflow(session_id)
            reply = "I lost connection to the workflow engine. Let me continue helping you directly."
            add_turn(session_id, "assistant", reply)
            return ChatResponse(
                session_id=session_id, reply=reply,
                intent=Intent.JOB_APPLY, confidence=0.8,
            )

        # Get next step
        try:
            next_step = await temporal_client.get_current_step(workflow.workflow_id)
        except Exception:
            next_step = "completed"

        # Workflow done
        if not next_step or next_step in ("creating_application", "completed"):
            try:
                await temporal_client.get_result(workflow.workflow_id)
            except Exception as e:
                logger.error(f"get_result error: {e}")

            workflow_manager.complete_workflow(session_id)
            reply = "✅ Your application has been submitted successfully! Our HR team will reach out within 2 business days."
            add_turn(session_id, "assistant", reply)
            return ChatResponse(
                session_id=session_id, reply=reply,
                intent=Intent.JOB_APPLY, confidence=1.0,
                metadata={"step": "completed"},
            )

        reply = self._get_question(next_step)
        add_turn(session_id, "assistant", reply)
        return ChatResponse(
            session_id=session_id, reply=reply,
            intent=Intent.JOB_APPLY, confidence=1.0,
            metadata={"step": next_step},
        )

    def _get_question(self, step: str) -> str:
        questions = {
            "job":            "Which job are you applying for?",
            "name":           "What is your full name?",
            "email":          "What is your email address?",
            "experience":     "How many years of experience do you have?",
            "resume":         "Please upload your resume (PDF or TXT).",
            "additional_info":"Is there anything else you'd like HR to know? (Type 'skip' to skip)",
        }
        return questions.get(step, "")

    def _is_likely_answer(self, step: str, message: str) -> bool:
        """Returns True if the message looks like a direct answer to the current step."""
        msg = message.strip().lower()
        if not msg:
            return False

        # Explicit question / command patterns = NOT an answer
        question_starts = (
            "what", "how", "why", "when", "where", "can you", "tell me",
            "show me", "i want to", "can i", "please", "could you",
            "give me", "connect me", "is there", "do you", "would you",
            "who are you", "what are",
        )
        if "?" in msg or msg.startswith(question_starts):
            return False

        if step == "email":
            return "@" in msg and "." in msg

        if step == "experience":
            number_words = {
                "zero", "one", "two", "three", "four", "five", "six",
                "seven", "eight", "nine", "ten", "fresher", "no experience"
            }
            return bool(re.search(r"\d+", msg)) or any(w in msg for w in number_words)

        if step == "name":
            words = msg.split()
            return 1 <= len(words) <= 5 and "@" not in msg

        if step == "job":
            return len(msg.split()) <= 8

        if step == "additional_info":
            return True  # Any text is a valid answer here

        return True
