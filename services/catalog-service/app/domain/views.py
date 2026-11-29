"""Map stored rows to public views. Pure; the only place floor prices are dropped."""

from decimal import Decimal
from typing import Any, Protocol

from agentbazaar_common.base import Money
from agentbazaar_common.catalog import AgentCard, ListingOut, ShopOut


class ShopRow(Protocol):
    id: str
    name: str
    persona: str
    rating: float
    delivery_days: int
    agent_app_id: str


class ListingRow(Protocol):
    id: str
    shop_id: str
    title: str
    category: str
    specs: dict[str, Any]
    list_price: Decimal
    stock: int


def shop_view(shop: ShopRow) -> ShopOut:
    return ShopOut(id=shop.id, name=shop.name, rating=shop.rating, delivery_days=shop.delivery_days)


def listing_view(listing: ListingRow) -> ListingOut:
    # floor_price is intentionally not read here: it must never leave the service.
    return ListingOut(
        id=listing.id,
        shop_id=listing.shop_id,
        title=listing.title,
        category=listing.category,
        specs=listing.specs,
        price=Money(amount=listing.list_price),
        stock=listing.stock,
    )


def agent_card(shop: ShopRow, categories: set[str]) -> AgentCard:
    return AgentCard(
        agent_id=f"seller:{shop.id}",
        shop=shop.name,
        categories=sorted(categories),
        endpoint=shop.agent_app_id,
        persona=shop.persona,
        rating=shop.rating,
    )
