"""The StrategicMarket actor: one instance per strategic purchase (ADR 0009).

Dapr runs its calls one at a time, on one pod, so two negotiations can never both win. The
offers and the winner are saved before a call returns, so they survive a crash. A reminder
fires at the next deadline to announce that an offer expired; correctness does not depend on
it, because the rules check the deadline on every read.

The sessions call the market; the market never calls a session (no deadlock).
"""

import logging
import time
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Any, ClassVar

from agentbazaar_common.events import (
    MARKET_BEST_OFFER_CHANGED,
    MARKET_CLOSED,
    MARKET_OFFER_CHANGED,
    MarketEvent,
)
from agentbazaar_common.market import MarketStatus, OpenMarket
from agentbazaar_common.session import Party
from dapr.actor import Actor, ActorInterface, Remindable, actormethod

from app.adapters.clients import EventPublisher
from app.adapters.views import MarketViews
from app.domain import market
from app.domain.market import MarketState, Refusal

log = logging.getLogger(__name__)
STATE_KEY = "market"
EXPIRY = "expiry"
Json = dict[str, Any]


@dataclass
class MarketDeps:
    events: EventPublisher
    views: MarketViews
    validity: float  # seconds a firm offer stands


class StrategicMarketInterface(ActorInterface):
    @actormethod(name="open")
    async def open(self, data: Json) -> Json: ...

    @actormethod(name="look")
    async def look(self, data: Json) -> Json: ...

    @actormethod(name="submit")
    async def submit(self, data: Json) -> Json: ...

    @actormethod(name="claim")
    async def claim(self, data: Json) -> Json: ...

    @actormethod(name="leave")
    async def leave(self, data: Json) -> Json: ...


class StrategicMarket(Actor, StrategicMarketInterface, Remindable):
    deps: ClassVar[MarketDeps | None] = None  # set once at startup (app/main.py)

    def _deps(self) -> MarketDeps:
        assert self.deps is not None, "market deps not wired"
        return self.deps

    async def _load(self) -> MarketState | None:
        found, raw = await self._state_manager.try_get_state(STATE_KEY)
        return MarketState.model_validate(raw) if found else None

    async def _market(self) -> MarketState:
        state = await self._load()
        if state is None:
            raise LookupError("market not open")  # -> 500: the session retries its turn
        return state

    async def _store(self, old: MarketState | None, new: MarketState) -> None:
        """Save, then move the reminder, then tell the others. Nothing to do if unchanged."""
        if new == old:
            return
        new.revision = old.revision + 1 if old else 1
        await self._state_manager.set_state(STATE_KEY, new.model_dump(mode="json"))
        await self._state_manager.save_state()
        now, deps = time.time(), self._deps()
        await self._schedule_expiry(new, now)
        event = MarketEvent(market=market.view(new, now))
        await deps.views.put(event.market)
        if new.status is not MarketStatus.OPEN:
            log.info("market %s closed: %s", new.market_id, new.status)
            await deps.events.publish(MARKET_CLOSED, event)
        elif old is not None:
            same_best = market.cheapest(old) == market.cheapest(new)
            topic = MARKET_OFFER_CHANGED if same_best else MARKET_BEST_OFFER_CHANGED
            await deps.events.publish(topic, event)

    async def _schedule_expiry(self, s: MarketState, now: float) -> None:
        if s.status is MarketStatus.OPEN and s.offers:
            due = max(min(o.expires_at for o in s.offers.values()) - now, 0)
            await self.register_reminder(EXPIRY, b"", timedelta(seconds=due))
        else:
            await self.unregister_reminder(EXPIRY)

    async def open(self, data: Json) -> Json:
        """Idempotent: opening an existing market returns it unchanged."""
        state = await self._load()
        if state is None:
            state = market.opened(OpenMarket.model_validate(data))
            await self._store(None, state)
            log.info("market %s opened: %s", state.market_id, sorted(state.sessions.values()))
        return market.view(state, time.time()).model_dump(mode="json")

    async def look(self, data: Json) -> Json:
        state = await self._market()
        return market.look(state, data["sessionId"], time.time()).model_dump(mode="json")

    async def submit(self, data: Json) -> Json:
        old = await self._market()
        new, refusal = market.submit(
            old,
            data["sessionId"],
            Decimal(data["price"]),
            data["round"],
            time.time(),
            self._deps().validity,
        )
        return await self._answer(old, new, refusal)

    async def claim(self, data: Json) -> Json:
        old = await self._market()
        new, refusal = market.claim(
            old,
            data["sessionId"],
            Decimal(data["price"]),
            Party(data["acceptedBy"]),
            time.time(),
        )
        if refusal:
            log.info("market %s refused %s: %s", old.market_id, data["sessionId"], refusal)
        return await self._answer(old, new, refusal)

    async def leave(self, data: Json) -> Json:
        old = await self._market()
        return await self._answer(old, market.leave(old, data["sessionId"]), None)

    async def _answer(self, old: MarketState, new: MarketState, refusal: Refusal | None) -> Json:
        await self._store(old, new)
        return {"refusal": refusal}

    async def receive_reminder(
        self,
        name: str,
        state: bytes,
        due_time: timedelta,
        period: timedelta,
        ttl: timedelta | None = None,
    ) -> None:
        old = await self._load()
        if name == EXPIRY and old is not None and old.status is MarketStatus.OPEN:
            await self._store(old, market.expire(old, time.time()))
