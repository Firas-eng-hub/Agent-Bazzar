"""The Dapr subscription and the live WebSocket feed."""

from typing import Any, cast

from agentbazaar_common.events import LIVE_TOPICS
from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from fastapi import status as http

from app.adapters.live import LiveHub
from app.api.deps import SettingsDep
from app.domain.events import event_owner
from app.domain.tokens import InvalidToken, verify

router = APIRouter()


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
