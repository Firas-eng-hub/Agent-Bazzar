"""buyer-agent, negotiation-service and escrow-service, called through the Dapr sidecar."""

from agentbazaar_common.dapr import DaprInvokeError, DaprInvoker
from agentbazaar_common.escrow import EscrowView
from agentbazaar_common.events import INTENT_CREATED
from agentbazaar_common.intent import IntentStart, IntentView
from agentbazaar_common.session import SessionView


async def _get_or_none(dapr: DaprInvoker, app_id: str, method: str) -> object | None:
    try:
        return await dapr.invoke(app_id, method)
    except DaprInvokeError as e:
        if e.status_code == 404:
            return None
        raise


class AgentsClient:
    def __init__(
        self,
        dapr: DaprInvoker,
        *,
        buyer_app_id: str,
        negotiation_app_id: str,
        escrow_app_id: str,
        pubsub: str,
    ) -> None:
        self.dapr, self.pubsub = dapr, pubsub
        self.buyer, self.negotiation, self.escrow = buyer_app_id, negotiation_app_id, escrow_app_id

    async def start_intent(self, start: IntentStart) -> None:
        """Async on purpose: the buyer agent picks intent.created up from pub/sub."""
        await self.dapr.publish(self.pubsub, INTENT_CREATED, start.model_dump(mode="json"))

    async def intent(self, intent_id: str) -> IntentView | None:
        body = await _get_or_none(self.dapr, self.buyer, f"intents/{intent_id}")
        return IntentView.model_validate(body) if body else None

    async def session(self, session_id: str) -> SessionView | None:
        body = await _get_or_none(self.dapr, self.negotiation, f"sessions/{session_id}")
        return SessionView.model_validate(body) if body else None

    async def escrow_view(self, escrow_id: str) -> EscrowView | None:
        body = await _get_or_none(self.dapr, self.escrow, f"escrows/{escrow_id}")
        return EscrowView.model_validate(body) if body else None
