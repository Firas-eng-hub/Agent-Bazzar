"""One turn of a session, written against ports so it is unit-testable without Dapr.

The caller (the actor) saves the returned state first, then publishes the events.
"""

from dataclasses import dataclass, field
from typing import Protocol

from agentbazaar_common.base import Money
from agentbazaar_common.events import (
    NEGOTIATION_AGREED,
    NEGOTIATION_FAILED,
    NEGOTIATION_MESSAGE,
    MessageEvent,
    SessionEvent,
)
from agentbazaar_common.guardrail import CheckRequest, Verdict
from agentbazaar_common.session import (
    AgentMove,
    NegotiationMode,
    Party,
    SessionStatus,
    TurnRequest,
)
from pydantic import BaseModel

from app.domain import protocol, strategic
from app.domain.market import Board
from app.domain.state import SessionState
from app.domain.strategic import MarketPort


class Unavailable(Exception):
    """An agent or the guardrail could not be reached; the turn is retried later."""


class AgentPort(Protocol):
    async def turn(self, app_id: str, req: TurnRequest) -> AgentMove: ...


class GuardrailPort(Protocol):
    async def check(self, req: CheckRequest) -> Verdict: ...


@dataclass
class StepResult:
    state: SessionState
    events: list[tuple[str, BaseModel]] = field(default_factory=list)
    progressed: bool = False  # False = nothing happened, retry on the next reminder


def _closed(state: SessionState) -> StepResult:
    topic = NEGOTIATION_AGREED if state.status is SessionStatus.AGREED else NEGOTIATION_FAILED
    return StepResult(state, [(topic, SessionEvent(session=state.view()))], True)


class Engine:
    def __init__(
        self,
        agents: AgentPort,
        guardrail: GuardrailPort,
        turn_timeout: float,
        market: MarketPort | None = None,
    ) -> None:
        self.agents, self.guardrail, self.turn_timeout = agents, guardrail, turn_timeout
        self.market = market

    async def step(self, s: SessionState, now: float) -> StepResult:
        if s.mode is not NegotiationMode.STRATEGIC or s.turn is None:
            return await self._turn(s, now, None)
        assert self.market is not None and s.intent_id is not None, "strategic session, no market"
        try:
            board = await self.market.look(s.intent_id, s.session_id)
            if strategic.lost(board, s):
                return _closed(protocol.end(s, SessionStatus.FAILED, strategic.LOST, now))
            result = await self._turn(s, now, board)
            if result.state.terminal and result.state.status is not SessionStatus.AGREED:
                await self.market.leave(s.intent_id, s.session_id)
        except Unavailable:  # fail closed like the guardrail, but never past the turn timeout
            if protocol.timed_out(s, now, self.turn_timeout):
                return self._timeout(s, now)
            return StepResult(s)
        return result

    def _timeout(self, s: SessionState, now: float) -> StepResult:
        return _closed(protocol.end(s, SessionStatus.FAILED, f"{s.turn} turn timed out", now))

    async def _turn(self, s: SessionState, now: float, board: Board | None) -> StepResult:
        """board: what the market knows, for a strategic session."""
        party = s.turn
        if party is None:
            return StepResult(s)
        resumed = strategic.resume(board, s, party) if board else None
        won = board is not None and strategic.won(board, s)  # decided: too late to time out
        if protocol.timed_out(s, now, self.turn_timeout) and not won:
            return self._timeout(s, now)
        request = self._request(s, party, board)
        try:
            move = resumed or await self.agents.turn(s.app_id(party), request)
        except Unavailable:
            return StepResult(s)
        msg = protocol.to_message(s, party, move)
        error = protocol.protocol_error(s, party, msg)
        if error:
            return _closed(protocol.end(s, SessionStatus.FAILED, f"protocol: {error}", now))
        check = CheckRequest(
            session_id=s.session_id,
            buyer_id=s.buyer_id,
            category=s.category,
            party=party,
            message=msg,
            mandate=s.mandate,
        )
        try:
            verdict = await self.guardrail.check(check)  # fail closed: no verdict, no move
        except Unavailable:
            return StepResult(s)
        if not verdict.allow:
            rules = ", ".join(sorted({v.rule for v in verdict.violations}))
            reason = f"{party} message blocked by guardrail: {rules}"
            return _closed(protocol.end(s, SessionStatus.BLOCKED, reason, now))
        nxt = protocol.apply(s, party, msg, now)
        if board is not None and self.market is not None:
            refused = await strategic.record(self.market, nxt, party)
            if refused:
                return _closed(protocol.end(s, SessionStatus.FAILED, refused, now))
        event = MessageEvent(
            session_id=s.session_id,
            buyer_id=s.buyer_id,
            shop_id=s.shop_id,
            message=msg,
            best_other=request.best_other,
        )
        result = StepResult(nxt, [(NEGOTIATION_MESSAGE, event)], True)
        if nxt.terminal:
            result.events += _closed(nxt).events
        return result

    @staticmethod
    def _request(s: SessionState, party: Party, board: Board | None) -> TurnRequest:
        return TurnRequest(
            session=s.view(),
            mandate=s.mandate.mandate if party is Party.BUYER else None,
            best_other=Money(amount=board.rival) if board and board.rival is not None else None,
        )
