"""The StrategicMarket actor with the SDK's mock actor (in-memory state and reminders)."""

from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from agentbazaar_common.events import (
    MARKET_BEST_OFFER_CHANGED,
    MARKET_CLOSED,
    MARKET_OFFER_CHANGED,
    MarketEvent,
)
from agentbazaar_common.market import MarketView
from app.adapters import market_actor
from app.adapters.market_actor import EXPIRY, MarketDeps, StrategicMarket
from conftest import NOW
from dapr.actor.runtime.mock_actor import create_mock_actor

TZ, MD = "neg-1-techzone", "neg-1-medina"
OPEN = {"marketId": "int-1", "buyerId": "u42", "sessions": {TZ: "techzone", MD: "medina"}}


class World:
    """Records events and views, and holds the clock."""

    def __init__(self) -> None:
        self.now = NOW
        self.topics: list[str] = []
        self.view: MarketView | None = None

    def time(self) -> float:
        return self.now

    async def publish(self, topic: str, event: MarketEvent) -> None:
        self.topics.append(topic)

    async def put(self, view: MarketView) -> None:
        self.view = view


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> Iterator[World]:
    w = World()
    monkeypatch.setattr(market_actor, "time", w)
    StrategicMarket.deps = MarketDeps(w, w, 30.0)  # type: ignore[arg-type]
    yield w
    StrategicMarket.deps = None


def offer(sid: str, price: str, rnd: int = 1) -> dict[str, Any]:
    return {"sessionId": sid, "price": price, "round": rnd}


def reminders(actor: StrategicMarket) -> dict[str, Any]:
    return actor._state_manager._mock_reminders  # type: ignore[attr-defined,no-any-return]


async def fire(actor: StrategicMarket) -> None:
    await actor.receive_reminder(EXPIRY, b"", timedelta(0), timedelta(0))


async def test_open_is_idempotent(world: World) -> None:
    actor = create_mock_actor(StrategicMarket, "int-1")
    await actor.open(OPEN)
    await actor.submit(offer(TZ, "1150"))
    again = await actor.open(OPEN)
    assert [o["shopId"] for o in again["offers"]] == ["techzone"]


async def test_every_change_is_announced_with_a_growing_revision(world: World) -> None:
    actor = create_mock_actor(StrategicMarket, "int-1")
    await actor.open(OPEN)
    await actor.submit(offer(TZ, "1150"))
    await actor.submit(offer(MD, "1200"))  # worse: the best offer stays the same
    await actor.submit(offer(MD, "1200"))  # a retry changes nothing: no event
    await actor.submit(offer(MD, "1100", 2))
    best, other = MARKET_BEST_OFFER_CHANGED, MARKET_OFFER_CHANGED
    assert world.topics == [best, other, best]
    assert world.view is not None and world.view.revision == 4  # open + 3 offers
    look = await actor.look({"sessionId": TZ})
    assert look["rival"] == "1100"


async def test_offers_and_deadline_survive_a_new_instance(world: World) -> None:
    """What Dapr does after a crash: a new object, the saved state."""
    first = create_mock_actor(StrategicMarket, "int-1")
    await first.open(OPEN)
    await first.submit(offer(MD, "1100"))
    saved = dict(first._state_manager._mock_state)  # type: ignore[attr-defined]
    world.now = NOW + 20
    second = create_mock_actor(StrategicMarket, "int-1", saved)
    mine = (await second.look({"sessionId": MD}))["mine"]
    assert (mine["price"], mine["expiresAt"]) == ("1100", NOW + 30)
    claim = {"sessionId": MD, "price": "1100", "acceptedBy": "buyer"}
    world.now = NOW + 30
    assert (await second.claim(claim))["refusal"] == "no valid firm offer"


async def test_the_reminder_follows_the_next_deadline(world: World) -> None:
    actor = create_mock_actor(StrategicMarket, "int-1")
    await actor.open(OPEN)
    await actor.submit(offer(MD, "1100"))
    world.now = NOW + 10
    await actor.submit(offer(TZ, "1150"))
    assert reminders(actor)[EXPIRY].due_time == timedelta(seconds=20)
    world.now = NOW + 30
    await fire(actor)  # Medina's offer is gone: TechZone is the best again
    assert world.topics[-1] == MARKET_BEST_OFFER_CHANGED
    assert world.view is not None and world.view.offers[0].shop_id == "techzone"
    assert reminders(actor)[EXPIRY].due_time == timedelta(seconds=10)


async def test_one_winner_closes_the_market(world: World) -> None:
    actor = create_mock_actor(StrategicMarket, "int-1")
    await actor.open(OPEN)
    await actor.submit(offer(MD, "1100"))
    win = {"sessionId": MD, "price": "1100", "acceptedBy": "buyer"}
    late = {"sessionId": TZ, "price": "1090", "acceptedBy": "seller"}
    answers = [await actor.claim(c) for c in (win, late, win)]
    assert [a["refusal"] for a in answers] == [None, "market closed", None]
    assert world.topics.count(MARKET_CLOSED) == 1 and EXPIRY not in reminders(actor)


async def test_a_market_that_was_never_opened_answers_with_an_error(world: World) -> None:
    with pytest.raises(LookupError):
        await create_mock_actor(StrategicMarket, "int-9").look({"sessionId": TZ})
