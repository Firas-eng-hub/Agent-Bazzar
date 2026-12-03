"""Escrow money endpoints: lock, release, refund. Only escrow-service may call them (TR-3)."""

from typing import Annotated, cast

from agentbazaar_common.escrow import FundsLock, FundsOut, FundsSettle
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status

from app.adapters.funds import FundsConflict, FundsRepo
from app.api.routes import Repo
from app.config import Settings
from app.domain.ledger import InsufficientFunds, LedgerError


def escrow_only(
    request: Request, caller: Annotated[str | None, Header(alias="dapr-caller-app-id")] = None
) -> None:
    cfg = cast(Settings, request.app.state.settings)
    if cfg.enforce_caller and caller not in cfg.escrow_caller_app_ids:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "only escrow-service may move funds")


router = APIRouter(prefix="/escrow", dependencies=[Depends(escrow_only)])


@router.get("/{escrow_id}")
async def funds(escrow_id: str, repo: Repo) -> FundsOut:
    return await FundsRepo(repo.session).state(escrow_id)


@router.post("/lock")
async def lock(req: FundsLock, repo: Repo) -> FundsOut:
    if await repo.user(req.user_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown user")
    try:
        return await FundsRepo(repo.session).lock(req.escrow_id, req.user_id, req.amount)
    except InsufficientFunds:
        raise HTTPException(status.HTTP_409_CONFLICT, "insufficient funds") from None
    except LedgerError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from None


async def _settle(req: FundsSettle, repo: Repo, release: bool) -> FundsOut:
    try:
        return await FundsRepo(repo.session).settle(
            req.escrow_id, req.user_id, req.shop_id, release
        )
    except FundsConflict as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from None


@router.post("/release")
async def release(req: FundsSettle, repo: Repo) -> FundsOut:
    return await _settle(req, repo, release=True)


@router.post("/refund")
async def refund(req: FundsSettle, repo: Repo) -> FundsOut:
    return await _settle(req, repo, release=False)
