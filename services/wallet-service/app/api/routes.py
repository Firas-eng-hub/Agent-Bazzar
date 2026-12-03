from collections.abc import AsyncIterator
from typing import Annotated, cast

from agentbazaar_common.base import Money
from agentbazaar_common.wallet import (
    Credentials,
    LedgerEntryOut,
    UserOut,
    VerifiedUser,
    WalletOut,
)
from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.adapters.db import Database
from app.adapters.repo import WalletRepo
from app.domain.ledger import user_account
from app.domain.passwords import verify_password

router = APIRouter()


async def get_repo(request: Request) -> AsyncIterator[WalletRepo]:
    db = cast(Database, request.app.state.db)
    async with db.sessions() as session:
        yield WalletRepo(session)


Repo = Annotated[WalletRepo, Depends(get_repo)]


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/auth/verify")
async def verify(creds: Credentials, repo: Repo) -> VerifiedUser:
    """Internal: called by the gateway at login. Same error for unknown email and bad password."""
    user = await repo.user_by_email(creds.email)
    if user is None or not verify_password(creds.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid credentials")
    return VerifiedUser(user_id=user.id, name=user.name)


@router.get("/wallets/{user_id}")
async def get_wallet(user_id: str, repo: Repo) -> WalletOut:
    if await repo.user(user_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown user")
    account = user_account(user_id)
    entries = [
        LedgerEntryOut(tx_id=e.tx_id, amount=e.amount, memo=e.memo, created_at=e.created_at)
        for e in await repo.entries(account)
    ]
    return WalletOut(
        user_id=user_id, balance=Money(amount=await repo.balance(account)), entries=entries
    )


@router.get("/users/{user_id}")
async def get_user(user_id: str, repo: Repo) -> UserOut:
    """Internal: escrow reads the buyer's email for the receipt (BR-17)."""
    user = await repo.user(user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown user")
    return UserOut(user_id=user.id, name=user.name, email=user.email)
