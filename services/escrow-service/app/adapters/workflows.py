from typing import Any

from agentbazaar_common.dapr import DaprInvoker
from dapr.ext.workflow.aio import DaprWorkflowClient

from app.workflows.escrow import escrow_workflow


class DaprWorkflows:
    def __init__(self) -> None:
        self.client = DaprWorkflowClient()

    async def exists(self, instance_id: str) -> bool:
        state = await self.client.get_workflow_state(instance_id, fetch_payloads=False)
        return state is not None

    async def start(self, instance_id: str, data: dict[str, Any]) -> None:
        # sidecar HTTP API, not the gRPC client: it carries the caller's traceparent (11.4)
        async with DaprInvoker() as dapr:
            await dapr.start_workflow(escrow_workflow.__name__, instance_id, data)
