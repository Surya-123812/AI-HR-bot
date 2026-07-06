from dataclasses import dataclass
from typing import Dict, Optional


@dataclass
class WorkflowSession:

    workflow_id: str
    active: bool = True


class WorkflowManager:

    def __init__(self):

        # session_id -> WorkflowSession
        self.active_workflows: Dict[str, WorkflowSession] = {}

    # ---------------------------------------------------------
    # Create
    # ---------------------------------------------------------

    def create_workflow(
        self,
        session_id: str,
        workflow_id: str,
    ):

        self.active_workflows[session_id] = WorkflowSession(
            workflow_id=workflow_id,
            active=True,
        )

    # ---------------------------------------------------------
    # Get
    # ---------------------------------------------------------

    def get_workflow(
        self,
        session_id: str,
    ) -> Optional[WorkflowSession]:

        return self.active_workflows.get(session_id)

    # ---------------------------------------------------------
    # Exists
    # ---------------------------------------------------------

    def has_active_workflow(
        self,
        session_id: str,
    ) -> bool:

        workflow = self.active_workflows.get(session_id)

        if workflow is None:
            return False

        return workflow.active

    # ---------------------------------------------------------
    # Complete
    # ---------------------------------------------------------

    def complete_workflow(
        self,
        session_id: str,
    ):

        workflow = self.active_workflows.get(session_id)

        if workflow:
            workflow.active = False

    # ---------------------------------------------------------
    # Remove
    # ---------------------------------------------------------

    def remove_workflow(
        self,
        session_id: str,
    ):

        if session_id in self.active_workflows:
            del self.active_workflows[session_id]


workflow_manager = WorkflowManager()