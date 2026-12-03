"""Stock held for an escrow (escrow-service only; Dapr ACL in M4). Idempotent by escrowId."""

from agentbazaar_common.escrow import ReservationIn, ReservationOut
from fastapi import APIRouter, HTTPException, status

from app.adapters.reservations import ReservationsRepo, UnknownListing
from app.api.routes import Repo
from app.domain.stock import Step, StockConflict

router = APIRouter(prefix="/internal/reservations")


async def _apply(
    repo: Repo, escrow_id: str, step: Step, listing: str | None = None
) -> ReservationOut:
    try:
        return await ReservationsRepo(repo.session).apply(escrow_id, step, listing)
    except UnknownListing:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown listing") from None
    except StockConflict as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from None


@router.post("")
async def reserve(req: ReservationIn, repo: Repo) -> ReservationOut:
    return await _apply(repo, req.escrow_id, "reserve", req.listing_id)


@router.post("/{escrow_id}/release")
async def release(escrow_id: str, repo: Repo) -> ReservationOut:
    return await _apply(repo, escrow_id, "release")


@router.post("/{escrow_id}/confirm")
async def confirm(escrow_id: str, repo: Repo) -> ReservationOut:
    return await _apply(repo, escrow_id, "confirm")
