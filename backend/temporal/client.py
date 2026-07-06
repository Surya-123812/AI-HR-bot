"""
client.py — Temporal client wrapper.
KEY FIX: All methods are wrapped in try/except so if Temporal server
is down, they raise TemporalUnavailableError instead of crashing the app.
"""
from temporalio.client import Client
from backend.temporal.workflows import RecruitmentWorkflow
from backend.utils.logger import get_logger

logger = get_logger(__name__)


class TemporalUnavailableError(Exception):
    """Raised when Temporal server is not reachable."""
    pass


class TemporalClient:

    def __init__(self):
        self.client = None

    async def connect(self):
        if self.client is None:
            try:
                self.client = await Client.connect("localhost:7233")
                logger.info("Connected to Temporal server")
            except Exception as e:
                self.client = None
                raise TemporalUnavailableError(f"Temporal server unreachable: {e}")
        return self.client

    async def is_available(self) -> bool:
        """Quick health check — returns False if Temporal is down."""
        try:
            await self.connect()
            return True
        except TemporalUnavailableError:
            return False

    async def start_workflow(self, workflow_id: str, initial_job: str = None):
        try:
            client = await self.connect()
            return await client.start_workflow(
                RecruitmentWorkflow.run,
                initial_job,
                id=workflow_id,
                task_queue="recruitment-task-queue",
            )
        except TemporalUnavailableError:
            raise
        except Exception as e:
            raise TemporalUnavailableError(f"Failed to start workflow: {e}")

    async def submit_answer(self, workflow_id: str, answer: str):
        try:
            client = await self.connect()
            handle = client.get_workflow_handle(workflow_id)
            await handle.signal(RecruitmentWorkflow.submit_answer, answer)
            return True
        except TemporalUnavailableError:
            raise
        except Exception as e:
            raise TemporalUnavailableError(f"Failed to signal workflow: {e}")

    async def get_current_step(self, workflow_id: str):
        try:
            client = await self.connect()
            handle = client.get_workflow_handle(workflow_id)
            return await handle.query(RecruitmentWorkflow.get_current_step)
        except TemporalUnavailableError:
            raise
        except Exception as e:
            logger.warning(f"get_current_step failed for {workflow_id}: {e}")
            return "completed"

    async def get_result(self, workflow_id: str):
        try:
            client = await self.connect()
            handle = client.get_workflow_handle(workflow_id)
            return await handle.result()
        except TemporalUnavailableError:
            raise
        except Exception as e:
            logger.warning(f"get_result failed for {workflow_id}: {e}")
            return {"status": "unknown"}

    async def submit_job(self, workflow_id: str, job_name: str):
        return await self.submit_answer(workflow_id, job_name)

    async def submit_resume(self, workflow_id: str, resume_path: str):
        return await self.submit_answer(workflow_id, resume_path)
