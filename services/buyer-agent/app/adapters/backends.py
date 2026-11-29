"""catalog and negotiation-service, called through the Dapr sidecar."""

from agentbazaar_common.catalog import AgentCard, ListingOut
from agentbazaar_common.dapr import DaprInvoker
from agentbazaar_common.session import OpenSession, SessionView
from pydantic import TypeAdapter

_cards = TypeAdapter(list[AgentCard])


class Backends:
    def __init__(self, dapr: DaprInvoker, catalog_app_id: str, negotiation_app_id: str) -> None:
        self.dapr, self.catalog, self.negotiation = dapr, catalog_app_id, negotiation_app_id

    async def listing(self, listing_id: str) -> ListingOut:
        return ListingOut.model_validate(
            await self.dapr.invoke(self.catalog, f"listings/{listing_id}")
        )

    async def seller_card(self, shop_id: str, category: str) -> AgentCard | None:
        cards = _cards.validate_python(
            await self.dapr.invoke(self.catalog, "agents", params={"category": category})
        )
        return next((c for c in cards if c.agent_id == f"seller:{shop_id}"), None)

    async def open_session(self, req: OpenSession) -> SessionView:
        body = await self.dapr.invoke(
            self.negotiation, "sessions", http_method="POST", json=req.model_dump(mode="json")
        )
        return SessionView.model_validate(body)
