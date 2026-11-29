from agentbazaar_common.dapr import DaprInvoker
from agentbazaar_common.events import GUARDRAIL_VIOLATION, ViolationEvent


class ViolationPublisher:
    def __init__(self, dapr: DaprInvoker, pubsub: str) -> None:
        self.dapr, self.pubsub = dapr, pubsub

    async def publish(self, event: ViolationEvent) -> None:
        await self.dapr.publish(self.pubsub, GUARDRAIL_VIOLATION, event.model_dump(mode="json"))
