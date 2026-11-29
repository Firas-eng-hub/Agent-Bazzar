"""buyer-agent and negotiation-service, called through the Dapr sidecar."""

from agentbazaar_common.dapr import DaprInvokeError, DaprInvoker
from agentbazaar_common.session import SessionView, StartNegotiation


class NegotiationClient:
    def __init__(self, dapr: DaprInvoker, buyer_app_id: str, negotiation_app_id: str) -> None:
        self.dapr, self.buyer, self.negotiation = dapr, buyer_app_id, negotiation_app_id

    async def start(self, req: StartNegotiation) -> SessionView:
        body = await self.dapr.invoke(
            self.buyer, "negotiations", http_method="POST", json=req.model_dump(mode="json")
        )
        return SessionView.model_validate(body)

    async def get(self, session_id: str) -> SessionView | None:
        try:
            body = await self.dapr.invoke(self.negotiation, f"sessions/{session_id}")
        except DaprInvokeError as e:
            if e.status_code == 404:
                return None
            raise
        return SessionView.model_validate(body)
