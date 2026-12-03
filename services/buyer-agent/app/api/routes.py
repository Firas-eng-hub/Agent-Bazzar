import logging
from typing import Annotated, Protocol, cast

from agentbazaar_common.base import Money
from agentbazaar_common.llm import LLMError
from agentbazaar_common.session import AgentMove, TurnRequest
from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.domain import text
from app.domain.strategy import decide

log = logging.getLogger(__name__)
router = APIRouter()


class Talker(Protocol):
    async def say(self, task: str, instance_id: str) -> str: ...


def get_talker(request: Request) -> Talker | None:
    return cast(Talker | None, request.app.state.talker)


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/turn")
async def turn(
    req: TurnRequest, talker: Annotated[Talker | None, Depends(get_talker)]
) -> AgentMove:
    if req.mandate is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "buyer turn needs the mandate")
    view = req.session
    d = decide(view, req.mandate)
    msg = text.fallback(view, d)
    if talker is not None:
        try:
            msg = text.clean(await talker.say(text.task(view, d), text.instance_id(view)))
        except LLMError as e:
            log.warning("LLM unavailable, using template: %s", e)  # TR-9 fallback
    price = Money(amount=d.price) if d.price is not None else None
    return AgentMove(type=d.type, price=price, text=msg)
