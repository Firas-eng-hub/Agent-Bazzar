"""How a strategic session uses its market during a turn. Pure decisions plus the port.

A turn writes in two places: the market first, then the session. If the service dies in
between, the turn is played again; resume() then repeats what the market already recorded
instead of asking the agent for a new, possibly different, move.
"""

from decimal import Decimal
from typing import Protocol

from agentbazaar_common.base import Money
from agentbazaar_common.market import MarketStatus
from agentbazaar_common.negotiation import MessageType
from agentbazaar_common.session import AgentMove, Party, SessionStatus

from app.domain.market import Board, Refusal
from app.domain.state import SessionState

LOST = "another shop won"


class MarketPort(Protocol):
    """Every method raises engine.Unavailable when the market cannot be reached."""

    async def look(self, market_id: str, session_id: str) -> Board: ...

    async def submit(
        self, market_id: str, session_id: str, price: Decimal, round: int
    ) -> Refusal | None: ...

    async def claim(
        self, market_id: str, session_id: str, price: Decimal, accepted_by: Party
    ) -> Refusal | None: ...

    async def leave(self, market_id: str, session_id: str) -> None: ...


def won(board: Board, s: SessionState) -> bool:
    return board.win is not None and board.win.session_id == s.session_id


def lost(board: Board, s: SessionState) -> bool:
    return board.status is not MarketStatus.OPEN and not won(board, s)


def resume(board: Board, s: SessionState, party: Party) -> AgentMove | None:
    """The move of this turn that the market already holds, after a crash before the save."""
    if board.win is not None and won(board, s):
        price, kind = board.win.price, MessageType.ACCEPT
        text = f"Agreed at {price} TND."
    elif party is Party.SELLER and board.mine is not None and board.mine.round == s.round:
        price, kind = board.mine.price, MessageType.COUNTER
        text = f"My offer stands at {price} TND."
    else:
        return None
    return AgentMove(type=kind, price=Money(amount=price), text=text)


async def record(market: MarketPort, s: SessionState, party: Party) -> str | None:
    """Write the turn just played to the market. Returns why the market refused it, if it did."""
    assert s.intent_id is not None  # checked by OpenSession
    last = s.messages[-1]
    refusal: Refusal | None = None
    if s.status is SessionStatus.AGREED and last.price is not None:
        refusal = await market.claim(s.intent_id, s.session_id, last.price.amount, party)
    elif not s.terminal and party is Party.SELLER and last.price is not None:
        refusal = await market.submit(s.intent_id, s.session_id, last.price.amount, last.round)
    if refusal is None:
        return None
    return LOST if refusal is Refusal.CLOSED else f"market: {refusal}"
