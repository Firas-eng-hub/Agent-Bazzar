from typing import Any

from dapr.ext.workflow.aio import DaprWorkflowClient

from app.workflows.escrow import escrow_workflow


class DaprWorkflows:
    def __init__(self) -> None:
        self.client = DaprWorkflowClient()

    async def exists(self, instance_id: str) -> bool:
        state = await self.client.get_workflow_state(instance_id, fetch_payloads=False)
        return state is not None

    async def start(self, instance_id: str, data: dict[str, Any]) -> None:
        await self.client.schedule_new_workflow(
            escrow_workflow, input=data, instance_id=instance_id
        )
