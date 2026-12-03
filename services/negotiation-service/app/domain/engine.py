"""One turn of a session, written against ports so it is unit-testable without Dapr.

The caller (the actor) saves the returned state first, then publishes the events.
"""

from dataclasses import dataclass, field
from typing import Protocol

from agentbazaar_common.events import (
    NEGOTIATION_AGREED,
    NEGOTIATION_FAILED,
    NEGOTIATION_MESSAGE,
    MessageEvent,
    SessionEvent,
)
from agentbazaar_common.guardrail import CheckRequest, Verdict
from agentbazaar_common.session import AgentMove, Party, SessionStatus, TurnRequest
from pydantic import BaseModel

from app.domain import protocol
from app.domain.state import SessionState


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
    def __init__(self, agents: AgentPort, guardrail: GuardrailPort, turn_timeout: float) -> None:
        self.agents, self.guardrail, self.turn_timeout = agents, guardrail, turn_timeout

    async def step(self, s: SessionState, now: float) -> StepResult:
        party = s.turn
        if party is None:
            return StepResult(s)
        if protocol.timed_out(s, now, self.turn_timeout):
            return _closed(protocol.end(s, SessionStatus.FAILED, f"{party} turn timed out", now))
        mandate = s.mandate.mandate if party is Party.BUYER else None
        try:
            move = await self.agents.turn(
                s.app_id(party), TurnRequest(session=s.view(), mandate=mandate)
            )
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
        event = MessageEvent(
            session_id=s.session_id, buyer_id=s.buyer_id, shop_id=s.shop_id, message=msg
        )
        result = StepResult(nxt, [(NEGOTIATION_MESSAGE, event)], True)
        if nxt.terminal:
            result.events += _closed(nxt).events
        return result
