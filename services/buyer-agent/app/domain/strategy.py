"""Buyer pricing. Pure and deterministic: the LLM never picks a price.

The buyer opens well below the list price and moves toward its cap
(min of list price and mandate max) round by round. It never offers above the
mandate (the guardrail checks that too) and accepts a seller price it would have
offered anyway.
"""

from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal

from agentbazaar_common.mandate import Mandate
from agentbazaar_common.negotiation import MAX_ROUNDS, MessageType
from agentbazaar_common.session import SessionView

OPENING_SHARE = Decimal("0.75")  # first offer = 75% of list price
# Share of the gap (cap - opening) given up by round 1..6.
STEPS = [Decimal(x) for x in ("0", "0.25", "0.45", "0.65", "0.80", "0.95")]


@dataclass(frozen=True)
class Decision:
    type: MessageType
    price: Decimal | None


def _floor_tnd(x: Decimal) -> Decimal:
    return x.quantize(Decimal("1"), rounding=ROUND_FLOOR)


def _last_price(view: SessionView, prefix: str) -> Decimal | None:
    for m in reversed(view.messages):
        if m.sender.startswith(prefix) and m.price is not None:
            return m.price.amount
    return None


def cap(view: SessionView, mandate: Mandate) -> Decimal:
    return min(view.list_price.amount, mandate.max_amount)


def bid(view: SessionView, mandate: Mandate) -> Decimal:
    top = cap(view, mandate)
    opening = min(_floor_tnd(view.list_price.amount * OPENING_SHARE), top)
    step = STEPS[min(view.round, MAX_ROUNDS) - 1]
    price = _floor_tnd(opening + (top - opening) * step)
    mine = _last_price(view, "buyer:")
    if mine is not None:
        price = max(price, mine)  # never go back down
    return min(price, top)


def decide(view: SessionView, mandate: Mandate) -> Decision:
    ask = _last_price(view, "seller:")
    if view.final_turn:
        ok = ask is not None and ask <= cap(view, mandate)
        return Decision(MessageType.ACCEPT, ask) if ok else Decision(MessageType.REJECT, None)
    mine = bid(view, mandate)
    if ask is not None and ask <= mine:
        return Decision(MessageType.ACCEPT, ask)
    return Decision(MessageType.OFFER, mine)
