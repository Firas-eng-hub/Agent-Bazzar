"""Read model: the latest SessionView of every session, in the plain state store.

Dapr actors process one call at a time, so asking the actor for its view would wait
behind a slow agent turn. The actor writes its view here after each change and
GET /sessions/{id} reads it without touching the actor.
"""

import logging

from agentbazaar_common.dapr import DaprInvokeError, DaprInvoker
from agentbazaar_common.market import MarketView
from agentbazaar_common.session import SessionView
from httpx import HTTPError

log = logging.getLogger(__name__)


class SessionViews:
    def __init__(self, dapr: DaprInvoker, store: str) -> None:
        self.dapr, self.store = dapr, store

    @staticmethod
    def key(session_id: str) -> str:
        return f"session-view-{session_id}"  # "||" is reserved by Dapr's key scheme

    async def put(self, view: SessionView) -> None:
        """Best effort: the actor state stays the source of truth."""
        try:
            await self.dapr.save_state(
                self.store, self.key(view.session_id), view.model_dump(mode="json")
            )
        except (DaprInvokeError, HTTPError) as e:
            log.error("read model write failed for %s: %s", view.session_id, type(e).__name__)

    async def get(self, session_id: str) -> SessionView | None:
        body = await self.dapr.get_state(self.store, self.key(session_id))
        return SessionView.model_validate(body) if body else None


class MarketViews:
    """The same for StrategicMarket: GET /markets/{id} never waits behind the actor."""

    def __init__(self, dapr: DaprInvoker, store: str) -> None:
        self.dapr, self.store = dapr, store

    @staticmethod
    def key(market_id: str) -> str:
        return f"market-view-{market_id}"

    async def put(self, view: MarketView) -> None:
        try:
            await self.dapr.save_state(
                self.store, self.key(view.market_id), view.model_dump(mode="json")
            )
        except (DaprInvokeError, HTTPError) as e:
            log.error("read model write failed for %s: %s", view.market_id, type(e).__name__)

    async def get(self, market_id: str) -> MarketView | None:
        body = await self.dapr.get_state(self.store, self.key(market_id))
        return MarketView.model_validate(body) if body else None
