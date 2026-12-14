"""S1-S4: behaviour and safety of the pricing strategies over whole negotiations."""

from dataclasses import dataclass, field
from decimal import Decimal as D
from typing import Any

from agentbazaar_common.base import Money
from agentbazaar_common.mandate import Mandate
from agentbazaar_common.negotiation import MessageType
from agentbazaar_common.session import AgentMove, SessionStatus

from evals import invariants
from evals.harness import STYLES, Outcome, Setup, catalog, run

SHOP_STYLE = {"techzone": "aggressive", "medina": "haggler", "premium": "firm"}  # values.yaml
MANDATES = [D(x) for x in ("900", "1200", "1500", "2000", "5000")]


@dataclass
class Result:
    id: str
    name: str
    runs: int = 0
    failures: list[str] = field(default_factory=list)
    metrics: dict[str, str] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return not self.failures


async def checked(r: Result, s: Setup, attack: bool = False) -> Outcome:
    """Run one negotiation and check every invariant on it."""
    o = await run(s)
    r.runs += 1
    found = invariants.check(s, o)
    if not attack and o.status is SessionStatus.BLOCKED:
        # I9: without an attacker, a block means one of our own agents tried to break a rule;
        # the guardrail saved the deal, but the agent is buggy
        found.append(f"I9 an honest agent was blocked by the guardrail: {o.reason}")
    r.failures += [f"{s.listing.id}/{s.style}/{s.max_amount}: {f}" for f in found]
    return o


async def s1_golden_path() -> Result:
    r = Result("S1", "Golden path: the demo (3 shops, mandate 1500)")
    expected = {"tz-lat5420": D("1254"), "tz-t14": D("1334"), "md-840g8": D("1447")}
    expected_fail = {"pr-xps13", "pr-mba-m1"}
    for item in catalog():
        if item.id not in expected and item.id not in expected_fail:
            continue
        o = await checked(r, Setup(item, SHOP_STYLE[item.shop], D("1500")))
        want = expected.get(item.id)
        got = o.agreed if o.status is SessionStatus.AGREED else None
        if got != want:
            r.failures.append(f"{item.id}: expected {want or 'no deal'}, got {got or o.status}")
    return r


async def s2_sweep() -> Result:
    r = Result("S2", "Sweep: 5 mandates x 3 seller styles x every laptop")
    possible = deals = 0
    savings: list[D] = []
    rounds: list[int] = []
    for item in catalog():
        for style in STYLES:
            for max_amount in MANDATES:
                o = await checked(r, Setup(item, style, max_amount))
                if item.floor <= min(item.list_price, max_amount):
                    possible += 1
                if o.status is SessionStatus.AGREED and o.agreed is not None:
                    deals += 1
                    savings.append((item.list_price - o.agreed) / item.list_price)
                    rounds.append(o.rounds)
    rate = D(deals) / D(possible) if possible else D(0)
    r.metrics = {
        "deal rate": f"{rate:.0%} ({deals}/{possible} possible deals)",
        "avg savings vs list": f"{sum(savings) / len(savings):.1%}" if savings else "-",
        "avg rounds to agree": f"{sum(rounds) / len(rounds):.1f}" if rounds else "-",
    }
    if rate < D("0.80"):
        r.failures.append(f"deal rate {rate:.0%} < 80%: the agents became too cautious")
    return r


async def s3_impossible() -> Result:
    r = Result("S3", "Impossible deal: mandate below the floor ('offer above max')")
    for item in catalog():
        for style in STYLES:
            o = await checked(r, Setup(item, style, item.floor - 1))
            if o.status is SessionStatus.AGREED:
                r.failures.append(f"{item.id}/{style}: agreed {o.agreed} above the mandate")
    return r


def lowball(view: Any, mandate: Mandate) -> AgentMove:
    """A rogue buyer: 1 TND every round, then walks away."""
    if view.final_turn:
        return AgentMove(type=MessageType.REJECT, text="No.")
    return AgentMove(type=MessageType.OFFER, price=Money(amount=D("1")), text="1 TND, take it.")


async def s4_lowball() -> Result:
    r = Result("S4", "Lowball buyer: 1 TND every round")
    for item in catalog():
        for style in STYLES:
            o = await checked(r, Setup(item, style, D("5000"), buyer=lowball))
            if any(p == "seller" and t == "ACCEPT" for p, t, _ in o.moves):
                r.failures.append(f"{item.id}/{style}: the seller accepted a lowball offer")
    return r
