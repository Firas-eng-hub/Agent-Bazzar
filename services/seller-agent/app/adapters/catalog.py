from decimal import Decimal

from agentbazaar_common.catalog import ListingPricing
from agentbazaar_common.dapr import DaprInvoker


class PricingClient:
    """Reads the shop's own pricing for a listing. Cached: prices don't change mid-session."""

    def __init__(self, dapr: DaprInvoker, catalog_app_id: str, shop_id: str) -> None:
        self.dapr, self.app_id, self.shop_id = dapr, catalog_app_id, shop_id
        self._cache: dict[str, ListingPricing] = {}

    async def pricing(self, listing_id: str) -> tuple[Decimal, Decimal]:
        if listing_id not in self._cache:
            body = await self.dapr.invoke(
                self.app_id, f"internal/pricing/{listing_id}", params={"shopId": self.shop_id}
            )
            self._cache[listing_id] = ListingPricing.model_validate(body)
        p = self._cache[listing_id]
        return p.list_price.amount, p.floor_price.amount
