"""The Dapr Workflow client behind the Workflows port (app/api/intents.py)."""

from typing import Any

from dapr.ext.workflow.aio import DaprWorkflowClient

from app.workflows.intent import intent_workflow


class DaprWorkflows:
    def __init__(self) -> None:
        self.client = DaprWorkflowClient()

    async def exists(self, instance_id: str) -> bool:
        return await self.client.get_workflow_state(instance_id, fetch_payloads=False) is not None

    async def start(self, instance_id: str, data: dict[str, Any]) -> None:
        await self.client.schedule_new_workflow(
            intent_workflow, input=data, instance_id=instance_id
        )

    async def raise_event(self, instance_id: str, name: str, data: dict[str, Any]) -> None:
        await self.client.raise_workflow_event(instance_id, name, data=data)
