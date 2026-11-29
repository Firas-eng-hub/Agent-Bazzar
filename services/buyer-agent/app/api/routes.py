import logging
import uuid
from typing import Annotated, Protocol, cast

from agentbazaar_common.base import Money
from agentbazaar_common.catalog import AgentCard, ListingOut
from agentbazaar_common.llm import LLMError
from agentbazaar_common.session import (
    AgentMove,
    OpenSession,
    SessionView,
    StartNegotiation,
    TurnRequest,
)
from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.config import Settings
from app.domain import text
from app.domain.strategy import decide

log = logging.getLogger(__name__)
router = APIRouter()


class Backends(Protocol):
    async def listing(self, listing_id: str) -> ListingOut: ...
    async def seller_card(self, shop_id: str, category: str) -> AgentCard | None: ...
    async def open_session(self, req: OpenSession) -> SessionView: ...


class Talker(Protocol):
    async def say(self, task: str, instance_id: str) -> str: ...


def get_backends(request: Request) -> Backends:
    return cast(Backends, request.app.state.backends)


def get_talker(request: Request) -> Talker | None:
    return cast(Talker | None, request.app.state.talker)


def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/negotiations", status_code=status.HTTP_201_CREATED)
async def start(
    req: StartNegotiation,
    backends: Annotated[Backends, Depends(get_backends)],
    cfg: SettingsDep,
) -> SessionView:
    """Open one session with the listing's seller (M3: fan out to 3 sellers in a workflow)."""
    listing = await backends.listing(req.listing_id)
    if listing.category != req.mandate.category:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "listing outside mandate")
    card = await backends.seller_card(listing.shop_id, listing.category)
    if card is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "no seller agent for this listing")
    return await backends.open_session(
        OpenSession(
            session_id=f"neg-{uuid.uuid4().hex[:12]}",
            listing_id=listing.id,
            listing_title=listing.title,
            category=listing.category,
            list_price=listing.price,
            buyer_id=req.mandate.sub,
            buyer_app_id=cfg.app_id,
            shop_id=listing.shop_id,
            seller_app_id=card.endpoint,
            mandate=req.mandate,
        )
    )


@router.post("/turn")
async def turn(
    req: TurnRequest, talker: Annotated[Talker | None, Depends(get_talker)]
) -> AgentMove:
    if req.mandate is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "buyer turn needs the mandate")
    view = req.session
    d = decide(view, req.mandate)
    msg = text.fallback(view, d)
    if talker is not None:
        try:
            msg = text.clean(await talker.say(text.task(view, d), text.instance_id(view)))
        except LLMError as e:
            log.warning("LLM unavailable, using template: %s", e)  # TR-9 fallback
    price = Money(amount=d.price) if d.price is not None else None
    return AgentMove(type=d.type, price=price, text=msg)
