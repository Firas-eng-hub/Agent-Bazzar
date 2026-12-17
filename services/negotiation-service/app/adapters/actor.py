"""The NegotiationSession actor: one instance per session id (TR-6).

The actor is the only writer of a session. A "drive" reminder plays one turn per firing:
it asks the current party's agent for a move, checks it, and saves the result. Reminders
are persisted by Dapr, so a session survives a crash of this service or of an agent: the
reminder fires again and the turn is retried until the turn timeout (BR-8).
"""

import logging
import time
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, ClassVar

from agentbazaar_common import tracing
from agentbazaar_common.events import NEGOTIATION_STARTED, SessionEvent
from agentbazaar_common.session import OpenSession
from dapr.actor import Actor, ActorInterface, Remindable, actormethod

from app.adapters.clients import EventPublisher
from app.adapters.views import SessionViews
from app.domain.engine import Engine
from app.domain.state import SessionState

log = logging.getLogger(__name__)
STATE_KEY = "session"
DRIVE = "drive"


@dataclass
class ActorDeps:
    engine: Engine
    events: EventPublisher
    views: SessionViews
    retry_period: timedelta


class NegotiationSessionInterface(ActorInterface):
    @actormethod(name="open")
    async def open(self, data: dict[str, Any]) -> dict[str, Any]: ...

    @actormethod(name="view")
    async def view(self) -> dict[str, Any] | None: ...


class NegotiationSession(Actor, NegotiationSessionInterface, Remindable):
    deps: ClassVar[ActorDeps | None] = None  # set once at startup (app/main.py)

    def _deps(self) -> ActorDeps:
        assert self.deps is not None, "actor deps not wired"
        return self.deps

    async def _load(self) -> SessionState | None:
        found, raw = await self._state_manager.try_get_state(STATE_KEY)
        return SessionState.model_validate(raw) if found else None

    async def _save(self, state: SessionState) -> None:
        await self._state_manager.set_state(STATE_KEY, state.model_dump(mode="json"))
        await self._state_manager.save_state()
        await self._deps().views.put(state.view())

    async def _drive_soon(self) -> None:
        period = self._deps().retry_period
        await self.register_reminder(DRIVE, b"", timedelta(seconds=0), period)

    async def open(self, data: dict[str, Any]) -> dict[str, Any]:
        """Idempotent: opening an existing session returns it unchanged."""
        existing = await self._load()
        if existing is not None:
            return existing.view().model_dump(mode="json")
        state = SessionState.opened(
            OpenSession.model_validate(data), time.time(), trace=tracing.current_traceparent()
        )
        await self._save(state)
        await self._drive_soon()
        log.info("session %s opened (%s vs %s)", state.session_id, state.buyer_id, state.shop_id)
        await self._deps().events.publish(NEGOTIATION_STARTED, SessionEvent(session=state.view()))
        return state.view().model_dump(mode="json")

    async def view(self) -> dict[str, Any] | None:
        state = await self._load()
        return state.view().model_dump(mode="json") if state else None

    async def receive_reminder(
        self,
        name: str,
        state: bytes,
        due_time: timedelta,
        period: timedelta,
        ttl: timedelta | None = None,
    ) -> None:
        if name != DRIVE:
            return
        session = await self._load()
        if session is None or session.terminal:
            await self.unregister_reminder(DRIVE)
            return
        with tracing.use(session.trace):  # each turn joins the trace the session was opened in
            await self._play_turn(session)

    async def _play_turn(self, session: SessionState) -> None:
        deps = self._deps()
        result = await deps.engine.step(session, time.time())
        if not result.progressed:
            return  # the periodic reminder retries
        await self._save(result.state)
        if result.state.terminal:
            await self.unregister_reminder(DRIVE)
            log.info("session %s ended: %s", session.session_id, result.state.status)
        else:
            await self._drive_soon()
        for topic, event in result.events:
            await deps.events.publish(topic, event)
