"""Which sellers to negotiate with, and which deal wins (BR-6). Pure and deterministic."""

from decimal import Decimal

from agentbazaar_common.base import Money
from agentbazaar_common.catalog import AgentCard, ListingOut, ShopOut
from agentbazaar_common.intent import Deal, Offer
from agentbazaar_common.mandate import Mandate
from agentbazaar_common.session import SessionStatus, SessionView

MAX_SELLERS = 3
# Sellers rarely give more than ~20% off, so a listing far above the budget is not worth
# a negotiation. The guardrail still caps every offer at the mandate max.
REACH = Decimal("1.25")


def session_id(intent_id: str, shop_id: str) -> str:
    return f"neg-{intent_id.removeprefix('int-')}-{shop_id}"


def matches(listing: ListingOut, mandate: Mandate) -> bool:
    if listing.category != mandate.category or listing.stock <= 0:
        return False
    if listing.price.amount > mandate.max_amount * REACH:
        return False
    min_ram = mandate.constraints.min_ram_gb
    ram = listing.specs.get("ramGb")
    return min_ram is None or (isinstance(ram, int) and ram >= min_ram)


def pick_offers(
    listings: list[ListingOut], cards: list[AgentCard], shops: list[ShopOut], mandate: Mandate
) -> list[Offer]:
    """The cheapest matching listing of each shop that has a seller agent, at most 3 shops."""
    agents = {c.agent_id.removeprefix("seller:"): c for c in cards}
    shop_info = {s.id: s for s in shops}
    best: dict[str, ListingOut] = {}
    for item in sorted(listings, key=lambda x: (x.price.amount, x.id)):
        if item.shop_id in agents and item.shop_id in shop_info and matches(item, mandate):
            best.setdefault(item.shop_id, item)
    offers = [
        Offer(
            session_id=session_id(mandate.intent_id, shop),
            listing_id=item.id,
            listing_title=item.title,
            category=item.category,
            list_price=item.price,
            shop_id=shop,
            seller_app_id=agents[shop].endpoint,
            shop_rating=shop_info[shop].rating,
            delivery_days=shop_info[shop].delivery_days,
        )
        for shop, item in best.items()
    ]
    return sorted(offers, key=lambda o: (o.list_price.amount, o.shop_id))[:MAX_SELLERS]


def best_deal(ended: list[SessionView], offers: list[Offer]) -> Deal | None:
    """Lowest agreed price wins; ties go to faster delivery, then the better-rated shop."""
    by_session = {o.session_id: o for o in offers}
    deals = [
        Deal(
            session_id=v.session_id,
            listing_id=v.listing_id,
            listing_title=v.listing_title,
            shop_id=v.shop_id,
            price=Money(amount=v.agreed_price.amount),
            delivery_days=by_session[v.session_id].delivery_days,
            shop_rating=by_session[v.session_id].shop_rating,
        )
        for v in ended
        if v.status is SessionStatus.AGREED
        and v.agreed_price is not None
        and v.session_id in by_session
    ]
    if not deals:
        return None
    return min(deals, key=lambda d: (d.price.amount, d.delivery_days, -d.shop_rating))
