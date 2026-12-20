"""catalog, negotiation-service, escrow-service and the intent read model, via Dapr.

Workflow activities run on the workflow worker's own event loop, so each call takes
a DaprInvoker made for it (see app/workflows/intent.py).
"""

from agentbazaar_common.catalog import AgentCard, ListingOut, ShopOut
from agentbazaar_common.dapr import DaprInvokeError, DaprInvoker
from agentbazaar_common.escrow import EscrowView, StartEscrow
from agentbazaar_common.intent import IntentView
from agentbazaar_common.market import OpenMarket
from agentbazaar_common.session import OpenSession, SessionView
from pydantic import TypeAdapter

from app.config import Settings

_cards = TypeAdapter(list[AgentCard])
_listings = TypeAdapter(list[ListingOut])
_shops = TypeAdapter(list[ShopOut])


def intent_key(intent_id: str) -> str:
    return f"intent-view-{intent_id}"


class Backends:
    def __init__(self, dapr: DaprInvoker, cfg: Settings) -> None:
        self.dapr, self.cfg = dapr, cfg

    async def market(
        self, category: str
    ) -> tuple[list[ListingOut], list[AgentCard], list[ShopOut]]:
        catalog = self.cfg.catalog_app_id
        listings = await self.dapr.invoke(catalog, "listings", params={"category": category})
        cards = await self.dapr.invoke(catalog, "agents", params={"category": category})
        shops = await self.dapr.invoke(catalog, "shops")
        return (
            _listings.validate_python(listings),
            _cards.validate_python(cards),
            _shops.validate_python(shops),
        )

    async def open_market(self, req: OpenMarket) -> None:
        await self.dapr.invoke(
            self.cfg.negotiation_app_id,
            "markets",
            http_method="POST",
            json=req.model_dump(mode="json"),
        )

    async def open_session(self, req: OpenSession) -> SessionView:
        body = await self.dapr.invoke(
            self.cfg.negotiation_app_id,
            "sessions",
            http_method="POST",
            json=req.model_dump(mode="json"),
        )
        return SessionView.model_validate(body)

    async def session(self, session_id: str) -> SessionView | None:
        try:
            body = await self.dapr.invoke(self.cfg.negotiation_app_id, f"sessions/{session_id}")
        except DaprInvokeError as e:
            if e.status_code == 404:
                return None
            raise
        return SessionView.model_validate(body)

    async def start_escrow(self, req: StartEscrow) -> EscrowView:
        body = await self.dapr.invoke(
            self.cfg.escrow_app_id, "escrows", http_method="POST", json=req.model_dump(mode="json")
        )
        return EscrowView.model_validate(body)

    async def save_intent(self, view: IntentView) -> None:
        await self.dapr.save_state(
            self.cfg.statestore_name, intent_key(view.intent_id), view.model_dump(mode="json")
        )

    async def intent(self, intent_id: str) -> IntentView | None:
        body = await self.dapr.get_state(self.cfg.statestore_name, intent_key(intent_id))
        return IntentView.model_validate(body) if body else None
