from decimal import Decimal

from agentbazaar_common.base import Money
from agentbazaar_common.catalog import AgentCard, ListingOut, ShopOut
from agentbazaar_common.mandate import MandateConstraints
from agentbazaar_common.session import SessionStatus
from app.domain.selection import best_deal, pick_offers, session_id
from helpers import mandate, view


def listing(
    id: str, shop: str, price: str, ram: int = 16, cat: str = "laptops", stock: int = 2
) -> ListingOut:
    return ListingOut(
        id=id,
        shop_id=shop,
        title=id,
        category=cat,
        specs={"ramGb": ram},
        price=Money(amount=Decimal(price)),
        stock=stock,
    )


SHOPS = [
    ShopOut(id="techzone", name="TechZone", rating=4.2, delivery_days=3),
    ShopOut(id="medina", name="Medina", rating=4.5, delivery_days=5),
    ShopOut(id="premium", name="Premium", rating=4.8, delivery_days=1),
]
CARDS = [
    AgentCard(
        agent_id=f"seller:{s.id}",
        shop=s.name,
        categories=["laptops"],
        endpoint=f"seller-{s.id}",
        persona="p",
        rating=s.rating,
    )
    for s in SHOPS
]
MARKET = [
    listing("tz-t14", "techzone", "1490"),
    listing("tz-lat", "techzone", "1390"),
    listing("md-840", "medina", "1650"),
    listing("md-idea", "medina", "1100", ram=8),
    listing("pr-mba", "premium", "1890"),  # above 1500 * 1.25
    listing("pr-xps", "premium", "1750"),
    listing("tz-a55", "techzone", "900", cat="phones"),
]


def test_one_cheapest_matching_listing_per_shop() -> None:
    m = mandate().model_copy(update={"constraints": MandateConstraints(min_ram_gb=16)})
    offers = pick_offers(MARKET, CARDS, SHOPS, m)
    assert [(o.shop_id, o.listing_id) for o in offers] == [
        ("techzone", "tz-lat"),
        ("medina", "md-840"),
        ("premium", "pr-xps"),
    ]
    assert offers[0].session_id == "neg-1-techzone" == session_id("int-1", "techzone")
    assert offers[0].seller_app_id == "seller-techzone" and offers[2].delivery_days == 1


def test_without_ram_constraint_the_cheaper_8gb_laptop_counts() -> None:
    offers = pick_offers(MARKET, CARDS, SHOPS, mandate())
    assert ("medina", "md-idea") in [(o.shop_id, o.listing_id) for o in offers]


def test_shops_without_agent_or_stock_are_skipped() -> None:
    market = [listing("tz-lat", "techzone", "1390", stock=0), listing("md-840", "medina", "1650")]
    offers = pick_offers(market, CARDS[1:2], SHOPS, mandate())
    assert [o.listing_id for o in offers] == ["md-840"]


def _ended(shop: str, status: SessionStatus, price: str | None) -> object:
    return view().model_copy(
        update={
            "session_id": session_id("int-1", shop),
            "shop_id": shop,
            "status": status,
            "agreed_price": Money(amount=Decimal(price)) if price else None,
        }
    )


def test_lowest_agreed_price_wins_then_delivery() -> None:
    offers = pick_offers(MARKET, CARDS, SHOPS, mandate())
    ended = [
        _ended("techzone", SessionStatus.AGREED, "1350"),
        _ended("medina", SessionStatus.FAILED, None),
        _ended("premium", SessionStatus.AGREED, "1350"),
    ]
    deal = best_deal(ended, offers)  # type: ignore[arg-type]
    assert deal is not None and deal.shop_id == "premium"  # same price, next-day delivery
    assert best_deal([ended[1]], offers) is None  # type: ignore[list-item]
