"""Starts intent workflows from intent.created and feeds them negotiation results."""

import logging
from typing import Annotated, Any, Protocol, cast

from agentbazaar_common.events import (
    INTENT_CREATED,
    NEGOTIATION_AGREED,
    NEGOTIATION_FAILED,
)
from agentbazaar_common.intent import IntentStart, IntentView
from agentbazaar_common.session import SessionView
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import ValidationError

from app.config import Settings
from app.workflows.intent import ended_event

log = logging.getLogger(__name__)
router = APIRouter()


class Workflows(Protocol):
    async def exists(self, instance_id: str) -> bool: ...
    async def start(self, instance_id: str, data: dict[str, Any]) -> None: ...
    async def raise_event(self, instance_id: str, name: str, data: dict[str, Any]) -> None: ...


class IntentReader(Protocol):
    async def intent(self, intent_id: str) -> IntentView | None: ...


def get_workflows(request: Request) -> Workflows:
    return cast(Workflows, request.app.state.workflows)


def get_reader(request: Request) -> IntentReader:
    return cast(IntentReader, request.app.state.intents)


WorkflowsDep = Annotated[Workflows, Depends(get_workflows)]


@router.get("/dapr/subscribe", include_in_schema=False)
async def subscriptions(request: Request) -> list[dict[str, str]]:
    pubsub = cast(Settings, request.app.state.settings).pubsub_name
    routes = {
        INTENT_CREATED: "/events/intent-created",
        NEGOTIATION_AGREED: "/events/negotiation-ended",
        NEGOTIATION_FAILED: "/events/negotiation-ended",
    }
    return [{"pubsubname": pubsub, "topic": t, "route": r} for t, r in routes.items()]


def _data(envelope: dict[str, Any]) -> dict[str, Any]:
    data = envelope.get("data")
    return data if isinstance(data, dict) else {}


@router.post("/events/intent-created", include_in_schema=False)
async def on_intent_created(request: Request, workflows: WorkflowsDep) -> dict[str, str]:
    """Idempotent: a redelivered event finds the workflow already running."""
    try:
        start = IntentStart.model_validate(_data(await request.json()))
    except ValidationError:
        return {"status": "DROP"}
    if start.signed.mandate.sub != start.buyer_id:
        return {"status": "DROP"}
    if not await workflows.exists(start.intent_id):
        await workflows.start(start.intent_id, start.model_dump(mode="json"))
        log.info("intent %s: workflow started", start.intent_id)
    return {"status": "SUCCESS"}


@router.post("/events/negotiation-ended", include_in_schema=False)
async def on_negotiation_ended(request: Request, workflows: WorkflowsDep) -> dict[str, str]:
    try:
        session = SessionView.model_validate(_data(await request.json()).get("session"))
    except ValidationError:
        return {"status": "DROP"}
    if session.intent_id is None:
        return {"status": "SUCCESS"}  # not opened by an intent workflow
    await workflows.raise_event(
        session.intent_id, ended_event(session.session_id), session.model_dump(mode="json")
    )
    return {"status": "SUCCESS"}


@router.get("/intents/{intent_id}")
async def get_intent(
    intent_id: str, reader: Annotated[IntentReader, Depends(get_reader)]
) -> IntentView:
    view = await reader.intent(intent_id)
    if view is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown intent")
    return view
