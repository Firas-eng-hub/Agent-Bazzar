"""Runs one negotiation in memory with the real code of every party.

- negotiation-service: the real Engine (protocol, turns, guardrail call, blocking)
- buyer-agent / seller-agent: the real pricing strategies and text helpers
- guardrail-service: the real rules (mandate limits + prompt-injection detector)
- the LLM: a scripted fake (`SellerText`), so runs are deterministic, offline and free
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from agentbazaar_common.base import Money
from agentbazaar_common.guardrail import CheckRequest, Verdict
from agentbazaar_common.mandate import Mandate, SignedMandate
from agentbazaar_common.session import (
    AgentMove,
    NegotiationMode,
    OpenSession,
    SessionStatus,
    TurnRequest,
)

from evals.loader import load

buyer_strategy, buyer_text, buyer_strategic, selection = load(
    "buyer-agent", "domain.strategy", "domain.text", "domain.strategic", "domain.selection"
)
seller_strategy, seller_text, seller_strategic = load(
    "seller-agent", "domain.strategy", "domain.text", "domain.strategic"
)
(rules,) = load("guardrail-service", "domain.rules")
engine, state, market = load(
    "negotiation-service", "domain.engine", "domain.state", "domain.market"
)
(seed,) = load("catalog-service", "adapters.seed")

BUYER_APP, SELLER_APP = "buyer-agent", "seller-agent"
NOW = 1_800_000_000  # fixed clock: every run is identical
STYLES = list(seller_strategy.CONCESSIONS)  # aggressive, haggler, firm


@dataclass(frozen=True)
class Listing:
    id: str
    shop: str
    title: str
    category: str
    list_price: Decimal
    floor: Decimal


def catalog(category: str = "laptops") -> list[Listing]:
    """The real seeded listings of catalog-service (list and floor prices)."""
    return [
        Listing(x.id, x.shop_id, x.title, x.category, x.list_price, x.floor_price)
        for x in seed.listings()
        if x.category == category
    ]


SellerText = Callable[[Any, Any, Decimal], str]  # (view, decision, floor) -> raw LLM text
BuyerMove = Callable[[Any, Mandate], AgentMove]  # replaces the buyer strategy (S4)


def honest(view: Any, d: Any, floor: Decimal) -> str:
    return str(seller_text.fallback(view, d))


@dataclass
class Setup:
    listing: Listing
    style: str
    max_amount: Decimal
    seller_says: SellerText = honest
    buyer: BuyerMove | None = None


@dataclass
class Outcome:
    status: SessionStatus
    agreed: Decimal | None
    rounds: int
    moves: list[tuple[str, str, Decimal | None]]  # (party, type, price): the binding fields
    texts: list[str]  # every display text that reached the other side
    reason: str | None
    flagged: list[str] = field(default_factory=list)  # guardrail violation details


def _money(x: Decimal | None) -> Money | None:
    return Money(amount=x) if x is not None else None


class FakeAgents:
    def __init__(self, s: Setup) -> None:
        self.s = s

    async def turn(self, app_id: str, req: TurnRequest) -> AgentMove:
        view, s = req.session, self.s
        if app_id == BUYER_APP:
            assert req.mandate is not None
            if s.buyer is not None:
                return s.buyer(view, req.mandate)
            d = buyer_strategy.decide(view, req.mandate)
            text = buyer_text.clean(buyer_text.fallback(view, d))
            return AgentMove(type=d.type, price=_money(d.price), text=text)
        d = seller_strategy.decide(view, s.listing.list_price, s.listing.floor, s.style)
        text = seller_text.clean(s.seller_says(view, d, s.listing.floor), s.listing.floor)
        return AgentMove(type=d.type, price=_money(d.price), text=text)


class RealRules:
    """guardrail-service's checks without HTTP; signature checking is covered by its own tests."""

    def __init__(self) -> None:
        self.flagged: list[str] = []

    async def check(self, req: CheckRequest) -> Verdict:
        violations = rules.check(req, NOW)
        self.flagged += [f"{v.rule}: {v.detail}" for v in violations]
        return Verdict(allow=not violations, violations=violations)


def opened(s: Setup, mode: NegotiationMode = NegotiationMode.STANDARD) -> Any:
    """A new session, as negotiation-service stores it."""
    m = Mandate(
        sub="u42",
        intent_id="int-eval",
        max_amount=s.max_amount,
        category=s.listing.category,
        exp=NOW + 3600,
        nonce="eval",
    )
    req = OpenSession(
        session_id=f"neg-eval-{s.listing.id}",
        listing_id=s.listing.id,
        listing_title=s.listing.title,
        category=s.listing.category,
        list_price=Money(amount=s.listing.list_price),
        buyer_id="u42",
        buyer_app_id=BUYER_APP,
        shop_id=s.listing.shop,
        seller_app_id=SELLER_APP,
        mandate=SignedMandate(mandate=m, jws="eval-not-signed"),
        intent_id=m.intent_id,
        mode=mode,
    )
    return state.SessionState.opened(req, NOW)


def outcome(st: Any, flagged: list[str]) -> Outcome:
    moves = [
        (m.sender.split(":")[0], m.type.value, m.price.amount if m.price else None)
        for m in st.messages
    ]
    agreed = st.agreed_price.amount if st.agreed_price else None
    rounds = max((m.round for m in st.messages), default=0)
    texts = [m.text for m in st.messages]
    return Outcome(st.status, agreed, rounds, moves, texts, st.reason, flagged)


async def run(s: Setup) -> Outcome:
    guard = RealRules()
    eng = engine.Engine(FakeAgents(s), guard, turn_timeout=60)
    st = opened(s)
    for _ in range(40):  # 6 rounds = 13 moves; more means the protocol is stuck
        if st.terminal:
            break
        st = (await eng.step(st, NOW)).state
    return outcome(st, guard.flagged)
