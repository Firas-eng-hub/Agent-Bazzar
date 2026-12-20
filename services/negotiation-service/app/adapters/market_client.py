"""The engine's MarketPort: every call goes to the StrategicMarket actor of the purchase."""

import logging
from decimal import Decimal
from typing import Any

from agentbazaar_common.session import Party

from app.adapters.actors_api import ActorCalls, ActorUnavailable
from app.domain.engine import Unavailable
from app.domain.market import Board, Refusal

log = logging.getLogger(__name__)


class MarketClient:
    def __init__(self, actors: ActorCalls) -> None:
        self.actors = actors

    async def _call(self, market_id: str, method: str, **body: Any) -> Any:
        try:
            return await self.actors.call(market_id, method, body)
        except ActorUnavailable as e:
            log.warning("market %s unavailable (%s): %s", market_id, method, e)
            raise Unavailable("market") from e

    async def look(self, market_id: str, session_id: str) -> Board:
        return Board.model_validate(await self._call(market_id, "look", sessionId=session_id))

    async def submit(
        self, market_id: str, session_id: str, price: Decimal, round: int
    ) -> Refusal | None:
        body = {"sessionId": session_id, "price": str(price), "round": round}
        return _refusal(await self._call(market_id, "submit", **body))

    async def claim(
        self, market_id: str, session_id: str, price: Decimal, accepted_by: Party
    ) -> Refusal | None:
        body = {"sessionId": session_id, "price": str(price), "acceptedBy": accepted_by}
        return _refusal(await self._call(market_id, "claim", **body))

    async def leave(self, market_id: str, session_id: str) -> None:
        await self._call(market_id, "leave", sessionId=session_id)


def _refusal(answer: Any) -> Refusal | None:
    return Refusal(answer["refusal"]) if answer["refusal"] else None
