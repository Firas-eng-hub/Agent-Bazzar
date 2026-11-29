"""Negotiation endpoints, the Dapr subscription and the live WebSocket feed."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, cast

from agentbazaar_common.base import Amount, CamelModel
from agentbazaar_common.events import LIVE_TOPICS
from agentbazaar_common.session import SessionView, StartNegotiation
from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi import status as http

from app.adapters.agents import NegotiationClient
from app.adapters.live import LiveHub
from app.api.deps import Catalog, SettingsDep, User
from app.domain.mandates import draft_mandate, event_owner
from app.domain.tokens import InvalidToken, verify

router = APIRouter()


class NegotiationIn(CamelModel):
    listing_id: str
    max_amount: Amount


def get_negotiations(request: Request) -> NegotiationClient:
    return cast(NegotiationClient, request.app.state.negotiations)


Negotiations = Annotated[NegotiationClient, Depends(get_negotiations)]


@router.post("/negotiations", status_code=http.HTTP_201_CREATED)
async def start_negotiation(
    body: NegotiationIn,
    user: User,
    catalog: Catalog,
    negotiations: Negotiations,
    settings: SettingsDep,
) -> SessionView:
    listing = await catalog.listing(body.listing_id)
    mandate = draft_mandate(
        user.user_id,
        listing.category,
        body.max_amount,
        datetime.now(UTC),
        timedelta(hours=settings.mandate_ttl_hours),
    )
    return await negotiations.start(StartNegotiation(listing_id=listing.id, mandate=mandate))


@router.get("/negotiations/{session_id}")
async def get_negotiation(session_id: str, user: User, negotiations: Negotiations) -> SessionView:
    session = await negotiations.get(session_id)
    if session is None or session.buyer_id != user.user_id:
        raise HTTPException(http.HTTP_404_NOT_FOUND, "unknown negotiation")
    return session


@router.get("/dapr/subscribe", include_in_schema=False)
async def subscriptions(settings: SettingsDep) -> list[dict[str, str]]:
    """Programmatic Dapr subscription: every live topic goes to /events/<topic>."""
    return [
        {"pubsubname": settings.pubsub_name, "topic": t, "route": f"/events/{t}"}
        for t in LIVE_TOPICS
    ]


@router.post("/events/{topic}", include_in_schema=False)
async def on_event(topic: str, request: Request) -> dict[str, str]:
    """CloudEvent from Dapr. Always SUCCESS: a UI event is not worth a redelivery."""
    if topic not in LIVE_TOPICS:
        return {"status": "DROP"}
    envelope: dict[str, Any] = await request.json()
    data = envelope.get("data")
    owner = event_owner(data) if isinstance(data, dict) else None
    if owner is not None:
        hub = cast(LiveHub, request.app.state.live)
        await hub.send(owner, {"topic": topic, "data": data})
    return {"status": "SUCCESS"}


@router.websocket("/live")
async def live(ws: WebSocket) -> None:
    """Browsers can't set headers on a WebSocket, so the JWT comes as ?token=."""
    settings = ws.app.state.settings
    try:
        user = verify(ws.query_params.get("token", ""), settings.jwt_secret)
    except InvalidToken:
        await ws.close(code=http.WS_1008_POLICY_VIOLATION)
        return
    await ws.accept()
    hub = cast(LiveHub, ws.app.state.live)
    hub.add(user.user_id, ws)
    try:
        while True:
            await ws.receive_text()  # we only push; reading detects the disconnect
    except WebSocketDisconnect:
        pass
    finally:
        hub.remove(user.user_id, ws)
