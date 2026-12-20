"""Buyer pricing in Strategic mode (ADR 0009). Pure and deterministic, like strategy.py.

The buyer bargains toward the Nash split between its best alternative and its *estimate* of
the shop's floor. The estimate uses only the prices the shop has shown: the real floor is
secret and never reaches this service.
"""

from decimal import Decimal

from agentbazaar_common.mandate import Mandate
from agentbazaar_common.negotiation import MAX_ROUNDS, MessageType
from agentbazaar_common.session import SessionView

from app.domain.strategy import OPENING_SHARE, STEPS, Decision, _floor_tnd, _last_price, cap

DELTA = Decimal("0.95")  # value kept by a payoff that arrives one round later
# Prior: the floor is equally likely anywhere from 70% to 100% of the list price.
FLOOR_SHARES = [Decimal(x) / 100 for x in range(70, 101)]
WIDTH = Decimal("0.20")  # how far a shop may be from an even concession pace


def _pace(rnd: int) -> Decimal:
    """Generic shop: gives up its margin evenly over the rounds (not a shop's real table)."""
    return Decimal(rnd) / (MAX_ROUNDS + 1)


def _asks(view: SessionView) -> list[tuple[int, Decimal]]:
    return [
        (m.round, m.price.amount)
        for m in view.messages
        if m.sender.startswith("seller:") and m.price is not None
    ]


def estimate_floor(view: SessionView) -> Decimal:
    """Bayesian update of the prior with each ask; returns the mean of the posterior."""
    top, asks = view.list_price.amount, _asks(view)
    floors = [top * share for share in FLOOR_SHARES]
    if asks:
        lowest = min(price for _, price in asks)
        floors = [f for f in floors if f <= lowest]  # a shop never asks below its floor
        if not floors:
            return lowest
    weights = []
    for floor in floors:
        weight = Decimal(1)
        for rnd, price in asks:
            conceded = (top - price) / (top - floor) if floor < top else Decimal(0)
            weight *= (-(((conceded - _pace(rnd)) / WIDTH) ** 2) / 2).exp()
        weights.append(weight)
    return sum((f * w for f, w in zip(floors, weights, strict=True)), Decimal(0)) / sum(weights)


def target(limit: Decimal, floor: Decimal) -> Decimal:
    """Nash split of the surplus between the buyer's limit and the estimated floor."""
    return min((limit + floor) / 2, limit)


def expected_next(view: SessionView, ask: Decimal, floor: Decimal) -> Decimal:
    """The shop's next ask: an even pace, or its last concession if that was smaller."""
    drop = max(ask - floor, Decimal(0)) / max(MAX_ROUNDS + 1 - view.round, 1)
    asks = _asks(view)
    if len(asks) >= 2:
        drop = min(drop, max(asks[-2][1] - asks[-1][1], Decimal(0)))
    return ask - drop


def decide(
    view: SessionView,
    mandate: Mandate,
    alternative: Decimal | None = None,
    delta: Decimal = DELTA,
) -> Decision:
    """alternative: the best firm offer of *another* shop (verified by the market)."""
    top = cap(view, mandate)
    limit = top if alternative is None else min(top, alternative)
    ask, mine = _last_price(view, "seller:"), _last_price(view, "buyer:")
    affordable = ask is not None and ask <= limit
    if view.final_turn:
        return Decision(MessageType.ACCEPT, ask) if affordable else _reject()
    if mine is not None and mine > limit:
        return _reject()  # another shop now asks less than we already offered here
    floor = estimate_floor(view)
    goal = target(limit, floor)
    opening = min(_floor_tnd(view.list_price.amount * OPENING_SHARE), goal)
    bid = _floor_tnd(opening + (goal - opening) * STEPS[min(view.round, MAX_ROUNDS) - 1])
    if mine is not None:
        bid = max(bid, mine)  # never go back down
    if ask is not None and affordable:
        waiting = delta * (top - expected_next(view, ask, floor))
        if ask <= bid or top - ask >= waiting:
            return Decision(MessageType.ACCEPT, ask)
    return Decision(MessageType.OFFER, bid)


def _reject() -> Decision:
    return Decision(MessageType.REJECT, None)
