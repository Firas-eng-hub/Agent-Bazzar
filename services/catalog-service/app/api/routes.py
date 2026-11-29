from collections.abc import AsyncIterator
from decimal import Decimal
from typing import Annotated, cast

from agentbazaar_common.base import Money
from agentbazaar_common.catalog import AgentCard, ListingOut, ListingPricing, ShopOut
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.adapters.db import Database
from app.adapters.repo import CatalogRepo
from app.domain.views import agent_card, listing_view, shop_view

router = APIRouter()


async def get_repo(request: Request) -> AsyncIterator[CatalogRepo]:
    db = cast(Database, request.app.state.db)
    async with db.sessions() as session:
        yield CatalogRepo(session)


Repo = Annotated[CatalogRepo, Depends(get_repo)]


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/shops")
async def list_shops(repo: Repo) -> list[ShopOut]:
    return [shop_view(s) for s in await repo.shops()]


@router.get("/listings")
async def search_listings(
    repo: Repo,
    category: str | None = None,
    max_price: Annotated[Decimal | None, Query(alias="maxPrice", ge=0)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> list[ListingOut]:
    return [listing_view(x) for x in await repo.search(category, max_price, q)]


@router.get("/listings/{listing_id}")
async def get_listing(listing_id: str, repo: Repo) -> ListingOut:
    listing = await repo.listing(listing_id)
    if listing is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown listing")
    return listing_view(listing)


@router.get("/agents")
async def agent_registry(repo: Repo, category: str | None = None) -> list[AgentCard]:
    """Seller agent cards, optionally only those selling a category."""
    categories = await repo.categories_by_shop()
    cards = [agent_card(s, categories.get(s.id, set())) for s in await repo.shops()]
    return [c for c in cards if category is None or category in c.categories]


@router.get("/internal/pricing/{listing_id}")
async def listing_pricing(
    listing_id: str, repo: Repo, shop_id: Annotated[str, Query(alias="shopId")]
) -> ListingPricing:
    """Floor price for the shop's own seller agent. Another shop gets the same 404 as a
    missing listing, so it can't even learn which ids exist."""
    listing = await repo.listing(listing_id)
    if listing is None or listing.shop_id != shop_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown listing")
    return ListingPricing(
        listing_id=listing.id,
        shop_id=listing.shop_id,
        list_price=Money(amount=listing.list_price),
        floor_price=Money(amount=listing.floor_price),
    )
