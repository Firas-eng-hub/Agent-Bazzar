from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated

from agentbazaar_common.base import CamelModel
from agentbazaar_common.catalog import AgentCard, ListingOut, ShopOut
from agentbazaar_common.wallet import Credentials, WalletOut
from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import Catalog, SettingsDep, User, Wallet
from app.domain.tokens import Principal, issue

router = APIRouter()


class TokenOut(CamelModel):
    access_token: str
    token_type: str = "bearer"


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/auth/login")
async def login(creds: Credentials, wallet: Wallet, settings: SettingsDep) -> TokenOut:
    user = await wallet.verify(creds)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid credentials")
    ttl = timedelta(minutes=settings.jwt_ttl_minutes)
    token = issue(Principal(user.user_id, user.name), settings.jwt_secret, ttl, datetime.now(UTC))
    return TokenOut(access_token=token)


@router.get("/wallet")
async def my_wallet(user: User, wallet: Wallet) -> WalletOut:
    return await wallet.wallet(user.user_id)


@router.get("/shops")
async def shops(catalog: Catalog) -> list[ShopOut]:
    return await catalog.shops()


@router.get("/listings")
async def listings(
    catalog: Catalog,
    category: str | None = None,
    max_price: Annotated[Decimal | None, Query(alias="maxPrice", ge=0)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> list[ListingOut]:
    return await catalog.listings(category, max_price, q)


@router.get("/listings/{listing_id}")
async def listing(listing_id: str, catalog: Catalog) -> ListingOut:
    return await catalog.listing(listing_id)


@router.get("/agents")
async def agents(catalog: Catalog, category: str | None = None) -> list[AgentCard]:
    return await catalog.agents(category)
