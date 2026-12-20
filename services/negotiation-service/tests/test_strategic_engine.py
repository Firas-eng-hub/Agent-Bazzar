"""Strategic sessions: how a turn uses the market, and what happens if the service dies between
the market write and the session write."""

from decimal import Decimal as D

import pytest
from agentbazaar_common.market import MarketStatus, OpenMarket
from agentbazaar_common.negotiation import MessageType
from agentbazaar_common.session import NegotiationMode, OpenSession, Party, SessionStatus
from app.domain import market
from app.domain.engine import Engine, StepResult, Unavailable
from app.domain.market import Board, Refusal
from app.domain.state import SessionState
from conftest import NOW, open_req
from test_engine import FakeAgents, FakeGuardrail, mv

T = MessageType
ME, OTHER = "neg-test1", "neg-other"


class Market:
    """The engine's MarketPort over the real rules, without an actor."""

    def __init__(self) -> None:
        shops = {ME: "techzone", OTHER: "medina"}
        self.state = market.opened(OpenMarket(market_id="int-1", buyer_id="u42", sessions=shops))
        self.down = False

    async def look(self, market_id: str, session_id: str) -> Board:
        assert market_id == "int-1"
        if self.down:
            raise Unavailable("market")
        return market.look(self.state, session_id, NOW)

    async def submit(self, market_id: str, sid: str, price: D, round: int) -> Refusal | None:
        self.state, refusal = market.submit(self.state, sid, price, round, NOW, 30)
        return refusal

    async def claim(self, market_id: str, sid: str, price: D, by: Party) -> Refusal | None:
        self.state, refusal = market.claim(self.state, sid, price, by, NOW)
        return refusal

    async def leave(self, market_id: str, sid: str) -> None:
        self.state = market.leave(self.state, sid)


@pytest.fixture
def s() -> SessionState:
    req = open_req().model_copy(update={"mode": NegotiationMode.STRATEGIC})
    return SessionState.opened(req, NOW)


async def play(s: SessionState, m: Market, agents: FakeAgents, now: float = NOW) -> StepResult:
    return await Engine(agents, FakeGuardrail(), 30, m).step(s, now)


async def test_the_agent_sees_the_other_shops_best_offer(s: SessionState) -> None:
    m, agents = Market(), FakeAgents(mv(T.OFFER, "1000"))
    await m.submit("int-1", OTHER, D("1100"), 1)
    r = await play(s, m, agents)
    best = agents.requests[0][1].best_other
    assert best is not None and best.amount == D("1100")
    assert r.events[0][1].best_other == best  # type: ignore[attr-defined]  # shown in the UI


async def test_a_counter_becomes_a_firm_offer(s: SessionState) -> None:
    m, agents = Market(), FakeAgents(mv(T.OFFER, "1000"), mv(T.COUNTER, "1200"))
    s = (await play(s, m, agents)).state
    await play(s, m, agents)
    assert m.state.offers[ME].price == D("1200")


async def test_an_accept_must_win_the_market(s: SessionState) -> None:
    m, agents = Market(), FakeAgents(mv(T.OFFER, "1000"), mv(T.ACCEPT, "1000"))
    s = (await play(s, m, agents)).state
    done = (await play(s, m, agents)).state
    assert done.status is SessionStatus.AGREED
    assert m.state.win is not None and m.state.win.session_id == ME


async def test_an_accept_loses_if_another_shop_won_during_the_turn(s: SessionState) -> None:
    m = Market()
    s = (await play(s, m, FakeAgents(mv(T.OFFER, "1000")))).state

    class Slow(FakeAgents):
        async def turn(self, app_id, req):  # type: ignore[no-untyped-def]
            await m.claim("int-1", OTHER, D("990"), Party.SELLER)
            return await super().turn(app_id, req)

    r = await play(s, m, Slow(mv(T.ACCEPT, "1000")))
    assert (r.state.status, r.state.reason) == (SessionStatus.FAILED, "another shop won")
    assert r.state.agreed_price is None
    assert m.state.win is not None and m.state.win.session_id == OTHER


async def test_a_session_stops_once_the_market_is_closed(s: SessionState) -> None:
    m, agents = Market(), FakeAgents()
    await m.claim("int-1", OTHER, D("990"), Party.SELLER)
    r = await play(s, m, agents)
    assert r.state.reason == "another shop won" and agents.requests == []


async def test_crash_after_the_claim_still_ends_agreed(s: SessionState) -> None:
    m, agents = Market(), FakeAgents(mv(T.OFFER, "1000"), mv(T.ACCEPT, "1000"))
    s = (await play(s, m, agents)).state
    await play(s, m, agents)  # the claim is recorded, but the new session state is lost
    again = await play(s, m, FakeAgents(), now=NOW + 60)  # no agent call; past the turn timeout
    assert again.state.status is SessionStatus.AGREED
    assert again.state.agreed_price is not None and again.state.agreed_price.amount == D("1000")


async def test_crash_after_the_offer_repeats_the_same_offer(s: SessionState) -> None:
    m, agents = Market(), FakeAgents(mv(T.OFFER, "1000"), mv(T.COUNTER, "1200"))
    s = (await play(s, m, agents)).state
    await play(s, m, agents)
    deadline = m.state.offers[ME].expires_at
    again = await play(s, m, FakeAgents())  # no agent call: it might name another price
    last = again.state.messages[-1]
    assert last.price is not None and (last.type, last.price.amount) == (T.COUNTER, D("1200"))
    assert m.state.offers[ME].expires_at == deadline


async def test_a_failed_session_leaves_the_market(s: SessionState) -> None:
    m, agents = Market(), FakeAgents(mv(T.REJECT))
    await play(s, m, agents)
    assert m.state.active == [OTHER] and m.state.status is MarketStatus.OPEN


async def test_market_down_means_no_move_until_the_timeout(s: SessionState) -> None:
    m, agents = Market(), FakeAgents()
    m.down = True
    r = await play(s, m, agents, now=NOW + 5)
    assert not r.progressed and agents.requests == []
    r = await play(s, m, agents, now=NOW + 31)
    assert r.state.reason == "buyer turn timed out"


def test_a_strategic_session_needs_its_market_id() -> None:
    raw = open_req().model_dump(mode="json") | {"mode": "strategic", "intentId": None}
    with pytest.raises(ValueError, match="intentId"):
        OpenSession.model_validate(raw)
