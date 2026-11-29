"""The actor wiring, with the Dapr SDK's mock actor (in-memory state and reminders)."""

from collections.abc import Iterator
from datetime import timedelta
from decimal import Decimal

import pytest
from agentbazaar_common.base import Money
from agentbazaar_common.events import NEGOTIATION_STARTED
from agentbazaar_common.negotiation import MessageType
from agentbazaar_common.session import AgentMove, SessionView
from app.adapters.actor import DRIVE, ActorDeps, NegotiationSession
from app.domain.engine import Engine
from conftest import open_req
from dapr.actor.runtime.mock_actor import create_mock_actor
from pydantic import BaseModel
from test_engine import FakeAgents, FakeGuardrail

T = MessageType


class FakeViews:
    def __init__(self) -> None:
        self.latest: dict[str, str] = {}

    async def put(self, view: SessionView) -> None:
        self.latest[view.session_id] = view.status


class FakeEvents:
    def __init__(self) -> None:
        self.topics: list[str] = []

    async def publish(self, topic: str, event: BaseModel) -> None:
        self.topics.append(topic)


@pytest.fixture
def events() -> Iterator[FakeEvents]:
    ev = FakeEvents()
    agents = FakeAgents(
        AgentMove(type=T.OFFER, price=Money(amount=Decimal("1350"))),
        AgentMove(type=T.ACCEPT, price=Money(amount=Decimal("1350"))),
    )
    views = FakeViews()
    engine = Engine(agents, FakeGuardrail(), 30)
    NegotiationSession.deps = ActorDeps(engine, ev, views, timedelta(seconds=3))  # type: ignore[arg-type]
    ev.views = views  # type: ignore[attr-defined]
    yield ev
    NegotiationSession.deps = None


async def fire(actor: NegotiationSession) -> None:
    await actor.receive_reminder(DRIVE, b"", timedelta(0), timedelta(seconds=3))


async def test_open_is_idempotent_and_drives_to_agreement(events: FakeEvents) -> None:
    actor = create_mock_actor(NegotiationSession, "neg-test1")
    body = open_req().model_dump(mode="json")
    first = await actor.open(body)
    again = await actor.open(body)
    assert first == again and first["status"] == "BUYER_TURN"
    assert events.topics == [NEGOTIATION_STARTED]
    assert DRIVE in actor._state_manager._mock_reminders  # type: ignore[attr-defined]

    await fire(actor)
    await fire(actor)
    view = await actor.view()
    assert view is not None and view["status"] == "AGREED"
    assert Decimal(view["agreedPrice"]["amount"]) == Decimal("1350")
    assert DRIVE not in actor._state_manager._mock_reminders  # type: ignore[attr-defined]
    assert events.views.latest == {"neg-test1": "AGREED"}  # type: ignore[attr-defined]


async def test_view_of_unknown_session_is_none(events: FakeEvents) -> None:
    actor = create_mock_actor(NegotiationSession, "neg-none")
    assert await actor.view() is None
