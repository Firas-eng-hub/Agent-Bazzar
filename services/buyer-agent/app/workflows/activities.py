"""Activities of the intent workflow: all its I/O, each one idempotent and retried."""

from typing import Any

import dapr.ext.workflow as wf
from agentbazaar_common.dapr import DaprInvoker
from agentbazaar_common.escrow import StartEscrow
from agentbazaar_common.events import INTENT_UPDATED, IntentEvent
from agentbazaar_common.intent import IntentStart, IntentView, Offer
from agentbazaar_common.market import OpenMarket
from agentbazaar_common.session import OpenSession

from app.adapters.backends import Backends
from app.config import Settings
from app.domain.selection import pick_offers

Json = dict[str, Any]
_cfg = Settings()


def configure(cfg: Settings) -> None:
    global _cfg
    _cfg = cfg


def _backends() -> Backends:
    return Backends(DaprInvoker(), _cfg)


async def intent_find_offers(ctx: wf.WorkflowActivityContext, inp: Json) -> list[Json]:
    start = IntentStart.model_validate(inp)
    b = _backends()
    async with b.dapr:
        listings, cards, shops = await b.market(start.signed.mandate.category)
    return [
        o.model_dump(mode="json") for o in pick_offers(listings, cards, shops, start.signed.mandate)
    ]


async def intent_open_session(ctx: wf.WorkflowActivityContext, inp: Json) -> None:
    """Idempotent: the session actor returns an already open session unchanged."""
    start, offer = IntentStart.model_validate(inp["start"]), Offer.model_validate(inp["offer"])
    req = OpenSession(
        session_id=offer.session_id,
        listing_id=offer.listing_id,
        listing_title=offer.listing_title,
        category=offer.category,
        list_price=offer.list_price,
        buyer_id=start.buyer_id,
        buyer_app_id=_cfg.app_id,
        shop_id=offer.shop_id,
        seller_app_id=offer.seller_app_id,
        mandate=start.signed,
        intent_id=start.intent_id,
        mode=start.mode,
    )
    b = _backends()
    async with b.dapr:
        await b.open_session(req)


async def intent_open_market(ctx: wf.WorkflowActivityContext, inp: Json) -> None:
    """Strategic mode only. Idempotent: the market actor returns an already open market."""
    b = _backends()
    async with b.dapr:
        await b.open_market(OpenMarket.model_validate(inp))


async def intent_start_escrow(ctx: wf.WorkflowActivityContext, inp: Json) -> str:
    b = _backends()
    async with b.dapr:
        return (await b.start_escrow(StartEscrow.model_validate(inp))).escrow_id


async def intent_poll_sessions(ctx: wf.WorkflowActivityContext, inp: list[str]) -> list[Json]:
    b = _backends()
    async with b.dapr:
        views = [await b.session(sid) for sid in inp]
    return [v.model_dump(mode="json") for v in views if v is not None]


async def intent_record(ctx: wf.WorkflowActivityContext, inp: Json) -> None:
    """Read model for GET /intents/{id}, then the live event for the UI."""
    view = IntentView.model_validate(inp)
    b = _backends()
    async with b.dapr:
        await b.save_intent(view)
        await b.dapr.publish(
            _cfg.pubsub_name, INTENT_UPDATED, IntentEvent(intent=view).model_dump(mode="json")
        )


ALL = (
    intent_find_offers,
    intent_open_market,
    intent_open_session,
    intent_poll_sessions,
    intent_start_escrow,
    intent_record,
)
