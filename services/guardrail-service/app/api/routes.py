import logging
import time
from typing import Annotated, Protocol, cast

from agentbazaar_common.dapr import DaprInvokeError
from agentbazaar_common.escrow import MandateCheck
from agentbazaar_common.events import ViolationEvent
from agentbazaar_common.guardrail import CheckRequest, Verdict
from agentbazaar_common.mandate import SignedMandate
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import APIRouter, Depends, HTTPException, Request, status
from httpx import HTTPError

from app.config import Settings
from app.domain.rules import check, verify_spend
from app.domain.signature import signature_error

log = logging.getLogger(__name__)
router = APIRouter()


class Publisher(Protocol):
    async def publish(self, event: ViolationEvent) -> None: ...


class Keys(Protocol):
    async def get(self, refresh: bool = False) -> Ed25519PublicKey: ...


def get_publisher(request: Request) -> Publisher:
    return cast(Publisher, request.app.state.publisher)


def get_keys(request: Request) -> Keys:
    return cast(Keys, request.app.state.keys)


def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


KeysDep = Annotated[Keys, Depends(get_keys)]


async def _signature(signed: SignedMandate, keys: Keys) -> str | None:
    """Fails closed: no key, no verdict (503). A bad signature is retried once with a
    fresh key, in case the wallet's key changed."""
    try:
        error = signature_error(signed, await keys.get())
        if error:
            error = signature_error(signed, await keys.get(refresh=True))
    except (DaprInvokeError, HTTPError, ValueError) as e:
        log.error("mandate key unavailable: %s", type(e).__name__)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "mandate key unavailable") from e
    return error


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/check")
async def check_message(
    req: CheckRequest,
    publisher: Annotated[Publisher, Depends(get_publisher)],
    settings: Annotated[Settings, Depends(get_settings)],
    keys: KeysDep,
) -> Verdict:
    sig = await _signature(req.mandate, keys)
    violations = check(req, int(time.time()), settings.injection_detector, sig)
    if not violations:
        return Verdict(allow=True)
    log.warning(
        "blocked %s message in %s: %s", req.party, req.session_id, [v.rule for v in violations]
    )
    event = ViolationEvent(
        session_id=req.session_id,
        buyer_id=req.buyer_id,
        party=req.party,
        violations=violations,
        text=req.message.text,
    )
    await publisher.publish(event)
    return Verdict(allow=False, violations=violations)


@router.post("/mandates/verify")
async def verify_mandate(req: MandateCheck, keys: KeysDep) -> Verdict:
    """Escrow's final check: signature, expiry, owner, category and amount (BR-5)."""
    sig = await _signature(req.signed, keys)
    violations = verify_spend(req, int(time.time()), sig)
    if violations:
        log.warning("mandate %s refused: %s", req.signed.mandate.intent_id, violations)
    return Verdict(allow=not violations, violations=violations)
