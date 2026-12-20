"""The strategic market of one purchase (ADR 0009). Pure: state in, new state out.

Holds each shop's firm offer and its deadline, and lets one negotiation win. The
StrategicMarket actor runs these rules one call at a time; every rule takes `now`, so a
late reminder can never make an expired offer acceptable.
"""

from decimal import Decimal
from enum import StrEnum

from agentbazaar_common.base import Amount, CamelModel
from agentbazaar_common.market import FirmOffer, MarketStatus, MarketView, OpenMarket, Win
from agentbazaar_common.session import Party


class Refusal(StrEnum):
    CLOSED = "market closed"
    UNKNOWN = "negotiation not in this market"
    LEFT = "negotiation already ended"
    EXPIRED = "no valid firm offer"
    PRICE = "price differs from the firm offer"
    RAISED = "a firm offer cannot be raised before it expires"
    OLD = "older than the current offer"


class MarketState(CamelModel):
    market_id: str
    buyer_id: str
    sessions: dict[str, str]  # session id -> shop id
    active: list[str]  # sessions still negotiating
    offers: dict[str, FirmOffer] = {}
    status: MarketStatus = MarketStatus.OPEN
    win: Win | None = None
    revision: int = 0  # set by the actor at each save


def opened(req: OpenMarket) -> MarketState:
    return MarketState(**req.model_dump(), active=list(req.sessions))


def view(s: MarketState, now: float) -> MarketView:
    offers = sorted(
        (o for o in s.offers.values() if o.valid(now)), key=lambda o: (o.price, o.session_id)
    )
    return MarketView(
        market_id=s.market_id,
        buyer_id=s.buyer_id,
        status=s.status,
        offers=offers,
        win=s.win,
        revision=s.revision,
    )


def _refusal(s: MarketState, session_id: str) -> Refusal | None:
    if session_id not in s.sessions:
        return Refusal.UNKNOWN
    if s.status is not MarketStatus.OPEN:
        return Refusal.CLOSED
    return None if session_id in s.active else Refusal.LEFT


def submit(
    s: MarketState, session_id: str, price: Decimal, round: int, now: float, validity: float
) -> tuple[MarketState, Refusal | None]:
    """Record a shop's firm offer. Idempotent per round: a retry does not extend the deadline."""
    if refusal := _refusal(s, session_id):
        return s, refusal
    old = s.offers.get(session_id)
    if old is not None:
        if round < old.round:
            return s, Refusal.OLD
        if round == old.round:
            return s, None if price == old.price else Refusal.PRICE
        if old.valid(now) and price > old.price:
            return s, Refusal.RAISED
    nxt = s.model_copy(deep=True)
    nxt.offers[session_id] = FirmOffer(
        session_id=session_id,
        shop_id=s.sessions[session_id],
        price=price,
        round=round,
        expires_at=now + validity,
    )
    return nxt, None


def best(s: MarketState, now: float, excluding: str | None = None) -> FirmOffer | None:
    """The lowest valid offer. excluding: a session sees only the *other* shops' offers."""
    valid = [o for k, o in s.offers.items() if k != excluding and o.valid(now)]
    return min(valid, key=lambda o: (o.price, o.session_id), default=None)


def cheapest(s: MarketState) -> tuple[str, Decimal] | None:
    """Session and price of the lowest recorded offer (expired ones are dropped by expire())."""
    prices = [(o.price, k) for k, o in s.offers.items()]
    price, session_id = min(prices, default=(None, ""))
    return (session_id, price) if price is not None else None


def claim(
    s: MarketState, session_id: str, price: Decimal, accepted_by: Party, now: float
) -> tuple[MarketState, Refusal | None]:
    """Ask to win. The first valid claim closes the market; repeating it gives the same answer."""
    wanted = Win(session_id=session_id, price=price, accepted_by=accepted_by)
    if s.win == wanted:
        return s, None
    if refusal := _refusal(s, session_id):
        return s, refusal
    if accepted_by is Party.BUYER:  # the buyer can only accept an offer that still stands
        offer = s.offers.get(session_id)
        if offer is None or not offer.valid(now):
            return s, Refusal.EXPIRED
        if offer.price != price:
            return s, Refusal.PRICE
    nxt = s.model_copy(deep=True)
    nxt.status, nxt.win, nxt.active = MarketStatus.WON, wanted, []
    return nxt, None


def leave(s: MarketState, session_id: str) -> MarketState:
    """A negotiation ended without a deal. The market closes when nobody is left."""
    if s.status is not MarketStatus.OPEN or session_id not in s.active:
        return s
    nxt = s.model_copy(deep=True)
    nxt.active.remove(session_id)
    nxt.offers.pop(session_id, None)  # nobody can accept it any more
    if not nxt.active:
        nxt.status = MarketStatus.NO_DEAL
    return nxt


def expire(s: MarketState, now: float) -> MarketState:
    """What the reminder does: drop the offers whose deadline has passed."""
    if all(o.valid(now) for o in s.offers.values()):
        return s
    nxt = s.model_copy(deep=True)
    nxt.offers = {k: o for k, o in s.offers.items() if o.valid(now)}
    return nxt


class Board(CamelModel):
    """What one session needs to know before it plays a turn."""

    status: MarketStatus
    rival: Amount | None = None  # best valid offer of another shop
    mine: FirmOffer | None = None
    win: Win | None = None


def look(s: MarketState, session_id: str, now: float) -> Board:
    other = best(s, now, excluding=session_id)
    return Board(
        status=s.status,
        rival=other.price if other else None,
        mine=s.offers.get(session_id),
        win=s.win,
    )
