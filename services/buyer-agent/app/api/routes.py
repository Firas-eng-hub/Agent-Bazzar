import logging
from typing import Annotated, Protocol, cast

from agentbazaar_common.base import Money
from agentbazaar_common.llm import LLMError
from agentbazaar_common.session import AgentMove, NegotiationMode, TurnRequest
from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.domain import strategic, text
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
    iid = text.instance_id(view)
    if view.mode is NegotiationMode.STRATEGIC:
        best_other = req.best_other.amount if req.best_other else None
        d = strategic.decide(view, req.mandate, best_other)
        iid = f"{iid}-{d.price or 0:.0f}"  # a retry may see a new best offer: new price, new text
    else:
        d = decide(view, req.mandate)
    msg = text.fallback(view, d)
    if talker is not None:
        try:
            msg = text.clean(await talker.say(text.task(view, d), iid))
        except LLMError as e:
            log.warning("LLM unavailable, using template: %s", e)  # TR-9 fallback
    price = Money(amount=d.price) if d.price is not None else None
    return AgentMove(type=d.type, price=price, text=msg)
