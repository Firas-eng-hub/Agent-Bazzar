"""Typed clients for backend services, all called through the Dapr sidecar."""

from decimal import Decimal

from agentbazaar_common.catalog import AgentCard, ListingOut, ShopOut
from agentbazaar_common.dapr import DaprInvokeError, DaprInvoker
from agentbazaar_common.wallet import Credentials, VerifiedUser, WalletOut
from pydantic import TypeAdapter

_shops = TypeAdapter(list[ShopOut])
_listings = TypeAdapter(list[ListingOut])
_cards = TypeAdapter(list[AgentCard])


class WalletClient:
    def __init__(self, dapr: DaprInvoker, app_id: str) -> None:
        self.dapr, self.app_id = dapr, app_id

    async def verify(self, creds: Credentials) -> VerifiedUser | None:
        try:
            body = await self.dapr.invoke(
                self.app_id, "auth/verify", http_method="POST", json=creds.model_dump(mode="json")
            )
        except DaprInvokeError as e:
            if e.status_code == 401:
                return None
            raise
        return VerifiedUser.model_validate(body)

    async def wallet(self, user_id: str) -> WalletOut:
        return WalletOut.model_validate(await self.dapr.invoke(self.app_id, f"wallets/{user_id}"))


class CatalogClient:
    def __init__(self, dapr: DaprInvoker, app_id: str) -> None:
        self.dapr, self.app_id = dapr, app_id

    async def shops(self) -> list[ShopOut]:
        return _shops.validate_python(await self.dapr.invoke(self.app_id, "shops"))

    async def listings(
        self, category: str | None, max_price: Decimal | None, q: str | None
    ) -> list[ListingOut]:
        params = {"category": category, "maxPrice": max_price, "q": q}
        clean = {k: str(v) for k, v in params.items() if v is not None}
        return _listings.validate_python(
            await self.dapr.invoke(self.app_id, "listings", params=clean)
        )

    async def listing(self, listing_id: str) -> ListingOut:
        return ListingOut.model_validate(
            await self.dapr.invoke(self.app_id, f"listings/{listing_id}")
        )

    async def agents(self, category: str | None) -> list[AgentCard]:
        params = {"category": category} if category else None
        return _cards.validate_python(await self.dapr.invoke(self.app_id, "agents", params=params))
