"""Seller pricing in Strategic mode (ADR 0009). Pure and deterministic, like strategy.py.

The shop follows its usual style, but undercuts a competing offer when it can do so without
going below its floor. If it cannot, it holds its price: it never explains why, because
"I can't go lower" would tell the buyer where the floor is.
"""

from decimal import Decimal

from agentbazaar_common.negotiation import MessageType
from agentbazaar_common.session import SessionView

from app.domain.strategy import Decision, _ceil_tnd, ask, guard, last_buyer_offer

UNDERCUT = Decimal("0.01")  # beat the competing price by 1% of the list price


def strategic_ask(
    view: SessionView, list_price: Decimal, floor: Decimal, style: str, rival: Decimal | None
) -> Decimal:
    usual = ask(view, list_price, floor, style)
    if rival is None or rival > usual:
        return usual
    lower = _ceil_tnd(rival - list_price * UNDERCUT)
    return min(usual, lower) if lower >= floor else usual


def decide(
    view: SessionView,
    list_price: Decimal,
    floor: Decimal,
    style: str,
    rival: Decimal | None = None,
) -> Decision:
    """rival: the best firm offer of another shop, without its name (verified by the market)."""
    current = strategic_ask(view, list_price, floor, style, rival)
    offer = last_buyer_offer(view)
    bid = offer.price.amount if offer and offer.price is not None else None
    if bid is not None and bid >= current:
        return guard(Decision(MessageType.ACCEPT, bid), floor)
    return guard(Decision(MessageType.COUNTER, current), floor)
