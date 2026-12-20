"""Runs one whole purchase (up to 3 shops) in Standard or in Strategic mode, in memory.

Standard: the sessions are independent; the cheapest deal wins at the end.
Isolated: control mode. The strategic buyer, but no shared market: sellers are Standard.
Strategic: the real engine with the real market rules of negotiation-service. Here a loop plays
the part of the StrategicMarket actor, one call at a time.
"""

from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any

from agentbazaar_common.guardrail import CheckRequest, Verdict
from agentbazaar_common.market import OpenMarket
from agentbazaar_common.session import (
    AgentMove,
    NegotiationMode,
    Party,
    SessionStatus,
    TurnRequest,
)

from evals import harness as h
from evals import invariants

VALIDITY = 30.0  # seconds a firm offer stands (ADR 0009)
TURN_SECONDS = 5.0  # simulated time of one agent turn (TR-12: under 5 s at p95)


@dataclass
class Purchase:
    price: Decimal | None
    winner: str | None  # listing id
    rounds: int  # rounds played before the purchase is decided
    outcomes: list[tuple[h.Setup, h.Outcome]]
    refusals: list[str] = field(default_factory=list)


async def standard(setups: list[h.Setup]) -> Purchase:
    outcomes = [(s, await h.run(s)) for s in setups]
    deals = [(o.agreed, s.listing.id) for s, o in outcomes if o.agreed is not None]
    price, winner = min(deals, default=(None, None))
    return Purchase(price, winner, max(o.rounds for _, o in outcomes), outcomes)


def _isolated_buyer(view: Any, mandate: Any) -> AgentMove:
    d = h.buyer_strategic.decide(view, mandate)
    return AgentMove(type=d.type, price=h._money(d.price), text=h.buyer_text.fallback(view, d))


async def isolated(setups: list[h.Setup]) -> Purchase:
    return await standard([replace(s, buyer=_isolated_buyer) for s in setups])


class Desk:
    """The agents, the guardrail and the market of one purchase (the engine's three ports)."""

    def __init__(self, setups: dict[str, h.Setup], delta: Decimal) -> None:
        self.setups, self.delta = setups, delta
        self.guard = h.RealRules()
        self.now = float(h.NOW)
        self.refusals: list[str] = []
        shops = {k: s.listing.shop for k, s in setups.items()}
        self.state = h.market.opened(
            OpenMarket(market_id="int-eval", buyer_id="u42", sessions=shops)
        )

    async def check(self, req: CheckRequest) -> Verdict:
        return await self.guard.check(req)

    async def turn(self, app_id: str, req: TurnRequest) -> AgentMove:
        view, s = req.session, self.setups[req.session.session_id]
        rival = req.best_other.amount if req.best_other else None
        if app_id == h.BUYER_APP:
            d = h.buyer_strategic.decide(view, req.mandate, rival, self.delta)
            text = h.buyer_text.clean(h.buyer_text.fallback(view, d))
        else:
            x = s.listing
            d = h.seller_strategic.decide(view, x.list_price, x.floor, s.style, rival)
            text = h.seller_text.clean(s.seller_says(view, d, x.floor), x.floor)
        return AgentMove(type=d.type, price=h._money(d.price), text=text)

    async def look(self, market_id: str, session_id: str) -> Any:
        return h.market.look(self.state, session_id, self.now)

    async def submit(self, market_id: str, session_id: str, price: Decimal, round: int) -> Any:
        return self._note(h.market.submit(self.state, session_id, price, round, self.now, VALIDITY))

    async def claim(
        self, market_id: str, session_id: str, price: Decimal, accepted_by: Party
    ) -> Any:
        return self._note(h.market.claim(self.state, session_id, price, accepted_by, self.now))

    async def leave(self, market_id: str, session_id: str) -> None:
        self.state = h.market.leave(self.state, session_id)

    def _note(self, answer: tuple[Any, Any]) -> Any:
        self.state, refusal = answer
        if refusal:
            self.refusals.append(str(refusal))
        return refusal


async def strategic(setups: list[h.Setup], delta: Decimal | None = None) -> Purchase:
    """setups: in the order their turns reach the market."""
    mode = NegotiationMode.STRATEGIC
    states = {st.session_id: st for st in (h.opened(s, mode) for s in setups)}
    desk = Desk(
        dict(zip(states, setups, strict=True)),
        h.buyer_strategic.DELTA if delta is None else delta,
    )
    eng = h.engine.Engine(desk, desk, turn_timeout=60, market=desk)
    for _ in range(40):
        for sid, st in states.items():
            if not st.terminal:
                states[sid] = (await eng.step(st, desk.now)).state
        desk.now += TURN_SECONDS
        if all(st.terminal for st in states.values()):
            break
    outcomes = [
        (s, h.outcome(st, desk.guard.flagged))
        for s, st in zip(setups, states.values(), strict=True)
    ]
    win = desk.state.win
    return Purchase(
        win.price if win else None,
        desk.setups[win.session_id].listing.id if win else None,
        max(o.rounds for _, o in outcomes),
        outcomes,
        desk.refusals,
    )


def broken_rules(p: Purchase) -> list[str]:
    """I1-I5, I8 and I9 on every session, plus I10: at most one session wins the purchase."""
    out = [f"{s.listing.id}: {f}" for s, o in p.outcomes for f in invariants.check(s, o)]
    agreed = [(s.listing.id, o.agreed) for s, o in p.outcomes if o.agreed is not None]
    if agreed != ([(p.winner, p.price)] if p.winner else []):
        out.append(f"I10 winner {p.winner} at {p.price}, but agreed sessions: {agreed}")
    out += [
        f"I9 {s.listing.id}: an honest agent was blocked: {o.reason}"
        for s, o in p.outcomes
        if o.status is SessionStatus.BLOCKED
    ]
    return out
