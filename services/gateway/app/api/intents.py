"""Intents: the user asks, reviews the mandate, approves it; the buyer agent takes over."""

from typing import Annotated, cast

from agentbazaar_common.base import Amount, CamelModel, Money
from agentbazaar_common.escrow import EscrowView
from agentbazaar_common.intent import IntentStart, IntentStatus, IntentView
from agentbazaar_common.mandate import MandateConstraints, MandateOut, MandateRequest, SignedMandate
from agentbazaar_common.session import NegotiationMode, SessionView
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi import status as http
from pydantic import Field

from app.adapters.agents import AgentsClient
from app.api.deps import SettingsDep, User, Wallet

router = APIRouter()


class IntentIn(CamelModel):
    category: str = Field(min_length=1, max_length=32)
    max_amount: Amount = Field(gt=0)
    min_ram_gb: int | None = Field(default=None, ge=0, le=256)


class ApproveIn(CamelModel):
    mode: NegotiationMode = NegotiationMode.STANDARD


def get_agents(request: Request) -> AgentsClient:
    return cast(AgentsClient, request.app.state.agents)


Agents = Annotated[AgentsClient, Depends(get_agents)]


@router.post("/intents", status_code=http.HTTP_201_CREATED)
async def create_intent(
    body: IntentIn, user: User, wallet: Wallet, settings: SettingsDep
) -> MandateOut:
    """Step 1: the wallet drafts a mandate. Nothing happens until the user approves it."""
    req = MandateRequest(
        user_id=user.user_id,
        category=body.category,
        max_amount=body.max_amount,
        constraints=MandateConstraints(min_ram_gb=body.min_ram_gb),
        ttl_hours=settings.mandate_ttl_hours,
    )
    return await wallet.issue_mandate(req)


@router.post("/intents/{intent_id}/approve", status_code=http.HTTP_202_ACCEPTED)
async def approve_intent(
    intent_id: str, user: User, wallet: Wallet, agents: Agents, body: ApproveIn | None = None
) -> IntentView:
    """Step 2: the wallet signs the mandate (BR-2) and the buyer agent is told to start."""
    mode = body.mode if body else NegotiationMode.STANDARD  # no body: clients from before ADR 0009
    out = await wallet.approve_mandate(intent_id, user.user_id)
    if out.jws is None:
        raise HTTPException(http.HTTP_409_CONFLICT, "mandate not signed")
    signed = SignedMandate(mandate=out.mandate, jws=out.jws)
    await agents.start_intent(
        IntentStart(intent_id=intent_id, buyer_id=user.user_id, signed=signed, mode=mode)
    )
    m = out.mandate
    return IntentView(
        intent_id=intent_id,
        buyer_id=user.user_id,
        category=m.category,
        max_amount=Money(amount=m.max_amount),
        status=IntentStatus.STARTING,
        mode=mode,
    )


@router.get("/intents/{intent_id}")
async def get_intent(intent_id: str, user: User, agents: Agents) -> IntentView:
    view = await agents.intent(intent_id)
    if view is None or view.buyer_id != user.user_id:
        raise HTTPException(http.HTTP_404_NOT_FOUND, "unknown intent")
    return view


@router.get("/negotiations/{session_id}")
async def get_negotiation(session_id: str, user: User, agents: Agents) -> SessionView:
    session = await agents.session(session_id)
    if session is None or session.buyer_id != user.user_id:
        raise HTTPException(http.HTTP_404_NOT_FOUND, "unknown negotiation")
    return session


@router.get("/escrows/{escrow_id}")
async def get_escrow(escrow_id: str, user: User, agents: Agents) -> EscrowView:
    view = await agents.escrow_view(escrow_id)
    if view is None or view.buyer_id != user.user_id:
        raise HTTPException(http.HTTP_404_NOT_FOUND, "unknown escrow")
    return view
