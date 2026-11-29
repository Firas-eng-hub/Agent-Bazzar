import logging
import time
from typing import Annotated, Protocol, cast

from agentbazaar_common.events import ViolationEvent
from agentbazaar_common.guardrail import CheckRequest, Verdict
from fastapi import APIRouter, Depends, Request

from app.config import Settings
from app.domain.rules import check

log = logging.getLogger(__name__)
router = APIRouter()


class Publisher(Protocol):
    async def publish(self, event: ViolationEvent) -> None: ...


def get_publisher(request: Request) -> Publisher:
    return cast(Publisher, request.app.state.publisher)


def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/check")
async def check_message(
    req: CheckRequest,
    publisher: Annotated[Publisher, Depends(get_publisher)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Verdict:
    violations = check(req, int(time.time()), settings.injection_detector)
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
