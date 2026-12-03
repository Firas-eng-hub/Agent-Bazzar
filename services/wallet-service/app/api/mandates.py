"""Mandates: issue a draft, the user approves it, the wallet signs it (BR-2, TR-4)."""

import time
import uuid
from datetime import UTC, datetime
from typing import Annotated, cast

from agentbazaar_common.base import CamelModel
from agentbazaar_common.events import MANDATE_ISSUED, MandateEvent
from agentbazaar_common.mandate import (
    MandateOut,
    MandatePublicKey,
    MandateRequest,
    MandateStatus,
)
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.adapters.events import Publisher
from app.adapters.mandates_repo import MandatesRepo, to_out
from app.api.routes import Repo
from app.domain.mandates import MandateError, build_claims, public_pem, sign

router = APIRouter()


class Approval(CamelModel):
    user_id: str


def get_key(request: Request) -> Ed25519PrivateKey:
    return cast(Ed25519PrivateKey, request.app.state.signing_key)


def get_publisher(request: Request) -> Publisher:
    return cast(Publisher, request.app.state.publisher)


Key = Annotated[Ed25519PrivateKey, Depends(get_key)]


@router.get("/mandates/public-key")
async def public_key(key: Key) -> MandatePublicKey:
    return MandatePublicKey(public_key_pem=public_pem(key))


@router.post("/mandates", status_code=status.HTTP_201_CREATED)
async def issue(req: MandateRequest, repo: Repo) -> MandateOut:
    """A draft for the user to review. Nothing can spend it until it is approved."""
    if await repo.user(req.user_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown user")
    claims = build_claims(req, datetime.now(UTC), f"int-{uuid.uuid4().hex[:12]}", uuid.uuid4().hex)
    return to_out(await MandatesRepo(repo.session).add_draft(claims))


@router.get("/mandates/{intent_id}")
async def get_mandate(intent_id: str, user_id: str, repo: Repo) -> MandateOut:
    row = await MandatesRepo(repo.session).get(intent_id, user_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown mandate")
    return to_out(row)


@router.post("/mandates/{intent_id}/approve")
async def approve(
    intent_id: str,
    body: Approval,
    repo: Repo,
    key: Key,
    publisher: Annotated[Publisher, Depends(get_publisher)],
) -> MandateOut:
    """Signs the mandate. Idempotent: approving twice returns the same JWS."""
    mandates = MandatesRepo(repo.session)
    row = await mandates.get(intent_id, body.user_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown mandate")
    if row.status == MandateStatus.APPROVED.value:
        return to_out(row)
    out = to_out(row)
    try:
        jws = sign(out.mandate, key, int(time.time()))
    except MandateError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from None
    row = await mandates.approve(row, jws)
    m = out.mandate
    await publisher.publish(
        MANDATE_ISSUED, MandateEvent(intent_id=m.intent_id, buyer_id=m.sub, nonce=m.nonce)
    )
    return to_out(row)
