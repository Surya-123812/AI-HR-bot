import asyncio

from temporalio.client import Client
from temporalio.worker import Worker

from backend.temporal.workflows import RecruitmentWorkflow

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


TASK_QUEUE = "recruitment-task-queue"


async def main():

    # Connect to Temporal Server
    client = await Client.connect("localhost:7233")

    # Create Worker
    worker = Worker(
        client,

        task_queue=TASK_QUEUE,

        workflows=[
            RecruitmentWorkflow,
        ],

        activities=[
            ask_job_activity,
            ask_name_activity,
            ask_email_activity,
            ask_experience_activity,
            ask_resume_activity,
            ask_additional_info_activity,
            create_application_activity,
            application_completed_activity,
        ],
    )

    print("=" * 60)
    print("Recruitment Worker Started")
    print(f"Task Queue : {TASK_QUEUE}")
    print("=" * 60)

    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())