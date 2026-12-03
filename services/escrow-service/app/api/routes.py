from typing import Annotated, Any, Protocol, cast

from agentbazaar_common.escrow import EscrowView, StartEscrow, escrow_id_for
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.domain.saga import initial_view

router = APIRouter()


class Workflows(Protocol):
    async def exists(self, instance_id: str) -> bool: ...
    async def start(self, instance_id: str, data: dict[str, Any]) -> None: ...


class Views(Protocol):
    async def view(self, escrow_id: str) -> EscrowView | None: ...


def get_workflows(request: Request) -> Workflows:
    return cast(Workflows, request.app.state.workflows)


def get_views(request: Request) -> Views:
    return cast(Views, request.app.state.views)


ViewsDep = Annotated[Views, Depends(get_views)]


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/escrows", status_code=status.HTTP_202_ACCEPTED)
async def start_escrow(
    req: StartEscrow,
    response: Response,
    workflows: Annotated[Workflows, Depends(get_workflows)],
    views: ViewsDep,
) -> EscrowView:
    """One escrow per mandate (BR-4): the id comes from the nonce, so a retried start
    returns the running escrow instead of charging again."""
    if req.signed.mandate.sub != req.buyer_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "mandate of another user")
    escrow_id = escrow_id_for(req.signed.mandate.nonce)
    if await workflows.exists(escrow_id):
        response.status_code = status.HTTP_200_OK
        return await views.view(escrow_id) or initial_view(escrow_id, req)
    await workflows.start(escrow_id, req.model_dump(mode="json"))
    return initial_view(escrow_id, req)


@router.get("/escrows/{escrow_id}")
async def get_escrow(escrow_id: str, views: ViewsDep) -> EscrowView:
    view = await views.view(escrow_id)
    if view is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown escrow")
    return view
