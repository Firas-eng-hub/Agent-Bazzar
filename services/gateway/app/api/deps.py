from typing import Annotated, cast

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.adapters.backends import CatalogClient, WalletClient
from app.config import Settings
from app.domain.tokens import InvalidToken, Principal, verify

_bearer = HTTPBearer(auto_error=False)


def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_wallet(request: Request) -> WalletClient:
    return cast(WalletClient, request.app.state.wallet)


def get_catalog(request: Request) -> CatalogClient:
    return cast(CatalogClient, request.app.state.catalog)


def current_user(
    settings: Annotated[Settings, Depends(get_settings)],
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Principal:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    try:
        return verify(creds.credentials, settings.jwt_secret)
    except InvalidToken:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token") from None


SettingsDep = Annotated[Settings, Depends(get_settings)]
Wallet = Annotated[WalletClient, Depends(get_wallet)]
Catalog = Annotated[CatalogClient, Depends(get_catalog)]
User = Annotated[Principal, Depends(current_user)]
