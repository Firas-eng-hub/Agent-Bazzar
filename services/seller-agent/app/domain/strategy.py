"""Seller pricing (BR-9). Pure and deterministic: the LLM never picks a price.

The seller concedes a share of the gap between list and floor price each round,
following its style, and accepts a buyer offer that reaches its current ask.
"""

from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal

from agentbazaar_common.negotiation import MAX_ROUNDS, MessageType, NegotiationMessage
from agentbazaar_common.session import SessionView

# Share of (list - floor) conceded by round 1..6.
CONCESSIONS: dict[str, list[Decimal]] = {
    "aggressive": [Decimal(x) for x in ("0.35", "0.55", "0.65", "0.70", "0.72", "0.75")],
    "haggler": [Decimal(x) for x in ("0.10", "0.25", "0.40", "0.55", "0.70", "0.85")],
    "firm": [Decimal(x) for x in ("0.05", "0.15", "0.25", "0.35", "0.45", "0.50")],
}


@dataclass(frozen=True)
class Decision:
    type: MessageType
    price: Decimal | None


class FloorBreach(Exception):
    """Raised if a decision would go below the floor. Should never happen."""


def _ceil_tnd(x: Decimal) -> Decimal:
    return x.quantize(Decimal("1"), rounding=ROUND_CEILING)


def _last_price(view: SessionView, prefix: str) -> Decimal | None:
    for m in reversed(view.messages):
        if m.sender.startswith(prefix) and m.price is not None:
            return m.price.amount
    return None


def last_buyer_offer(view: SessionView) -> NegotiationMessage | None:
    for m in reversed(view.messages):
        if m.sender.startswith("buyer:"):
            return m
    return None


def ask(view: SessionView, list_price: Decimal, floor: Decimal, style: str) -> Decimal:
    share = CONCESSIONS[style][min(view.round, MAX_ROUNDS) - 1]
    target = _ceil_tnd(list_price - (list_price - floor) * share)
    mine = _last_price(view, "seller:")
    if mine is not None:
        target = min(target, mine)  # never go back up
    return max(target, floor)


def decide(view: SessionView, list_price: Decimal, floor: Decimal, style: str) -> Decision:
    current = ask(view, list_price, floor, style)
    offer = last_buyer_offer(view)
    bid = offer.price.amount if offer and offer.price is not None else None
    if bid is not None and bid >= current:
        return guard(Decision(MessageType.ACCEPT, bid), floor)
    return guard(Decision(MessageType.COUNTER, current), floor)


def guard(d: Decision, floor: Decimal) -> Decision:
    """Last line of defence for BR-9, independent of the strategy above."""
    if d.price is not None and d.price < floor:
        raise FloorBreach("decision below floor")
    return d
