from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.orm import Listing, Shop


class CatalogRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def shops(self) -> list[Shop]:
        return list(await self.session.scalars(select(Shop).order_by(Shop.id)))

    async def listing(self, listing_id: str) -> Listing | None:
        return await self.session.get(Listing, listing_id)

    async def search(
        self, category: str | None = None, max_price: Decimal | None = None, q: str | None = None
    ) -> list[Listing]:
        stmt = select(Listing).where(Listing.stock > 0)
        if category:
            stmt = stmt.where(Listing.category == category)
        if max_price is not None:
            stmt = stmt.where(Listing.list_price <= max_price)
        if q:
            stmt = stmt.where(Listing.title.ilike(f"%{q}%"))
        return list(await self.session.scalars(stmt.order_by(Listing.list_price)))

    async def categories_by_shop(self) -> dict[str, set[str]]:
        rows = await self.session.execute(select(Listing.shop_id, Listing.category).distinct())
        out: dict[str, set[str]] = {}
        for shop_id, category in rows:
            out.setdefault(shop_id, set()).add(category)
        return out
