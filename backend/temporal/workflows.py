from datetime import timedelta

from temporalio import workflow
from temporalio.workflow import wait_condition

with workflow.unsafe.imports_passed_through():
    from backend.temporal.activities import (
        ask_job_activity,
        ask_name_activity,
        ask_email_activity,
        ask_experience_activity,
        ask_resume_activity,
        ask_additional_info_activity,
        create_application_activity,
        application_completed_activity,
    )


@workflow.defn
class RecruitmentWorkflow:

    def __init__(self):

        self.current_step = "job"

        self.answer = None

        self.job = ""
        self.name = ""
        self.email = ""
        self.experience = ""
        self.resume = ""
        self.additional_info = ""

    # ======================================================
    # SIGNAL
    # ======================================================

    @workflow.signal
    async def submit_answer(self, answer: str):

        self.answer = answer

    # ======================================================
    # QUERY
    # ======================================================

    @workflow.query
    def get_current_step(self):

        return self.current_step

    # ======================================================
    # INTERNAL HELPER
    # ======================================================

    async def wait_for_answer(self):

        await wait_condition(
            lambda: self.answer is not None
        )

        value = self.answer

        self.answer = None

        return value

    # ======================================================
    # WORKFLOW
    # ======================================================

    @workflow.run
    async def run(self, initial_job: str = None):

        # ---------------- JOB ----------------

        self.current_step = "job"

        if initial_job:
            self.job = initial_job
        else:
            await workflow.execute_activity(
                ask_job_activity,
                start_to_close_timeout=timedelta(seconds=30),
            )

            self.job = await self.wait_for_answer()

        # ---------------- NAME ----------------

        self.current_step = "name"

        await workflow.execute_activity(
            ask_name_activity,
            start_to_close_timeout=timedelta(seconds=30),
        )

        self.name = await self.wait_for_answer()

        # ---------------- EMAIL ----------------

        self.current_step = "email"

        await workflow.execute_activity(
            ask_email_activity,
            start_to_close_timeout=timedelta(seconds=30),
        )

        self.email = await self.wait_for_answer()

        # ---------------- EXPERIENCE ----------------

        self.current_step = "experience"

        await workflow.execute_activity(
            ask_experience_activity,
            start_to_close_timeout=timedelta(seconds=30),
        )

        self.experience = await self.wait_for_answer()

        # ---------------- RESUME ----------------

        self.current_step = "resume"

        await workflow.execute_activity(
            ask_resume_activity,
            start_to_close_timeout=timedelta(seconds=30),
        )

        self.resume = await self.wait_for_answer()

        # ---------------- ADDITIONAL INFO ----------------

        self.current_step = "additional_info"

        await workflow.execute_activity(
            ask_additional_info_activity,
            start_to_close_timeout=timedelta(seconds=30),
        )

        self.additional_info = await self.wait_for_answer()

        # ---------------- CREATE APPLICATION ----------------

        self.current_step = "creating_application"

        await workflow.execute_activity(
            create_application_activity,
            {
                "job": self.job,
                "name": self.name,
                "email": self.email,
                "experience": self.experience,
                "resume": self.resume,
                "additional_info": self.additional_info,
            },
            start_to_close_timeout=timedelta(minutes=1),
        )

        # ---------------- FINISH ----------------

        self.current_step = "completed"

        await workflow.execute_activity(
            application_completed_activity,
            start_to_close_timeout=timedelta(seconds=30),
        )

        return {
            "status": "completed",
            "job": self.job,
            "candidate_name": self.name,
            "email": self.email,
            "experience": self.experience,
            "resume": self.resume,
            "additional_info": self.additional_info,
        }