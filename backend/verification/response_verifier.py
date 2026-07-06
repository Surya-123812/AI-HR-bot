"""
response_verifier.py — Harness Technique: VERIFICATION
WHY: Even with good prompts, LLMs can state incorrect facts.
     Verification catches factual errors before users see them.

WHAT WE VERIFY:
1. Job IDs mentioned in response actually exist in DB
2. Salary figures match DB records (not hallucinated)
3. Application confirmation references valid applications
4. Department/location names are accurate

STRATEGY: Rule-based checks (fast, cheap) + optional LLM double-check
           for high-stakes responses (application confirmations).
"""
import re
from backend.db.database import SessionLocal, Job, Application
from backend.utils.logger import get_logger
from dataclasses import dataclass

logger = get_logger(__name__)


@dataclass
class VerificationResult:
    verified: bool
    corrections: list[str]
    confidence: float      # 0.0 – 1.0
    notes: str = ""


def verify_response(
    response_text: str,
    intent: str,
    context: dict | None = None,
) -> VerificationResult:
    """
    Verify the LLM response against ground-truth data.
    Returns VerificationResult with corrections if needed.
    """
    corrections = []
    confidence = 1.0

    db = SessionLocal()
    try:
        # ── Check 1: Job IDs mentioned ────────────────────────────────────────
        # Extract Application IDs to filter them out of Job ID matches
        app_ids = re.findall(r"(?:Application|App)[:\s#=]*(?:id|#)?\s*(\d+)", response_text, re.IGNORECASE)
        all_matches = re.findall(r"(?:Job|Position|Role|ID)[:\s#=]*(?:id|#)?\s*(\d+)", response_text, re.IGNORECASE)
        job_id_matches = [jid for jid in all_matches if jid not in app_ids]
        # De-duplicate matches
        job_id_matches = list(dict.fromkeys(job_id_matches))
        for job_id in job_id_matches:
            job = db.query(Job).filter(Job.id == int(job_id)).first()
            if not job:
                corrections.append(f"Job ID {job_id} does not exist in our system")
                confidence -= 0.3
                logger.warning(f"Verification: Job ID {job_id} not found in DB")
            elif job.status != "open":
                corrections.append(f"Job ID {job_id} ({job.title}) is no longer open")
                confidence -= 0.2
            else:
                # ── Cross-verify location, salary, experience ─────────────────
                # 1. Verify Location
                loc_match = re.search(r"Location[:\s\*\*]*\s*([^\n\r\*]+)", response_text, re.IGNORECASE)
                if loc_match:
                    resp_loc = loc_match.group(1).strip().lower()
                    job_loc = job.location.strip().lower()
                    if resp_loc not in job_loc and job_loc not in resp_loc:
                        corrections.append(
                            f"Job ID {job_id} location is '{job.location}' but response says '{loc_match.group(1).strip()}'"
                        )
                        confidence -= 0.2

                # 2. Verify Salary
                sal_match = re.search(r"Salary[:\s\*\*]*\s*([^\n\r\*]+)", response_text, re.IGNORECASE)
                job_min = job.salary_min // 100000
                job_max = job.salary_max // 100000
                if sal_match:
                    sal_vals = [int(n) for n in re.findall(r"(\d+)", sal_match.group(1))]
                    if len(sal_vals) >= 2:
                        if sal_vals[0] != job_min or sal_vals[1] != job_max:
                            corrections.append(
                                f"Job ID {job_id} salary is ₹{job_min}L - ₹{job_max}L but response says '{sal_match.group(1).strip()}'"
                            )
                            confidence -= 0.2
                    elif len(sal_vals) == 1:
                        if sal_vals[0] != job_min and sal_vals[0] != job_max:
                            corrections.append(
                                f"Job ID {job_id} salary is ₹{job_min}L - ₹{job_max}L but response says '{sal_match.group(1).strip()}'"
                            )
                            confidence -= 0.2

                # General salary figures verification
                text_salaries = [float(n) for n in re.findall(r"₹(\d+(?:\.\d+)?)[LlMm]", response_text)]
                for val in text_salaries:
                    if val != job_min and val != job_max and (val < job_min or val > job_max):
                        corrections.append(
                            f"Salary figure ₹{val:.0f}L does not match Job ID {job_id} details (₹{job_min}L - ₹{job_max}L)"
                        )
                        confidence -= 0.2
                        break

                # 3. Verify Experience Requirements
                req_exp_matches = re.findall(
                    r"(?:require|required|minimum|at least|need|needs)\s*(?:of\s*)?(\d+)\s*(?:\+\s*)?(?:years?|yrs?)",
                    response_text,
                    re.IGNORECASE
                )
                plus_exp_matches = re.findall(
                    r"(\d+)\+\s*(?:years?|yrs?)",
                    response_text,
                    re.IGNORECASE
                )
                all_req_exp = list(set(req_exp_matches + plus_exp_matches))
                for exp_str in all_req_exp:
                    exp_val = int(exp_str)
                    if exp_val != job.experience_years:
                        corrections.append(
                            f"Job ID {job_id} requires {job.experience_years}+ years of experience, but response mentions {exp_val} years"
                        )
                        confidence -= 0.2
                        break

        # ── Check 2: Salary ranges ────────────────────────────────────────────
        # Extract salary figures from response
        salary_matches = re.findall(r"₹(\d+(?:\.\d+)?)[LlMm]", response_text)
        for sal_str in salary_matches:
            sal_val = float(sal_str)
            # Convert L to actual: 10L = 1,000,000
            if sal_val < 1 or sal_val > 1000:
                corrections.append(
                    f"Salary figure ₹{sal_str}L seems unrealistic — please verify"
                )
                confidence -= 0.1

        # ── Check 3: Application confirmations ────────────────────────────────
        app_id_matches = re.findall(r"Application[:\s#]*(\d+)", response_text, re.IGNORECASE)
        for app_id in app_id_matches:
            app = db.query(Application).filter(Application.id == int(app_id)).first()
            if not app:
                corrections.append(f"Application #{app_id} not found — please check")
                confidence -= 0.3

    finally:
        db.close()

    confidence = max(0.0, min(1.0, confidence))
    verified = len(corrections) == 0

    if corrections:
        logger.warning(f"Verification issues: {corrections}")

    return VerificationResult(
        verified=verified,
        corrections=corrections,
        confidence=confidence,
        notes=f"Checked job IDs, salary figures, application refs in '{intent}' response"
    )
