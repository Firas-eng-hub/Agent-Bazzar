"""Saga activities. Each one is idempotent (keyed by escrowId), so a retry after a crash
or a timeout can never charge twice (TR-5). They run on the workflow worker's event loop,
so each call gets its own DaprInvoker.
"""

import logging
import random
from collections.abc import Awaitable, Callable
from typing import Any

import dapr.ext.workflow as wf
from agentbazaar_common.dapr import DaprInvoker
from agentbazaar_common.escrow import EscrowView, FundsState, StartEscrow
from agentbazaar_common.events import EscrowEvent

from app.adapters.clients import EscrowBackends, Refused
from app.config import Settings
from app.domain.saga import receipt

log = logging.getLogger(__name__)
Json = dict[str, Any]
Ctx = wf.WorkflowActivityContext
cfg = Settings()


def ok(**extra: Any) -> Json:
    return {"ok": True, "reason": None, **extra}


def refused(reason: str) -> Json:
    return {"ok": False, "reason": reason}


async def _call(fn: Callable[[EscrowBackends], Awaitable[Json]]) -> Json:
    """Refused -> a failed outcome (compensate). Other errors raise (the workflow retries)."""
    async with DaprInvoker() as dapr:
        try:
            return await fn(EscrowBackends(dapr, cfg))
        except Refused as e:
            return refused(str(e))


async def escrow_verify(ctx: Ctx, inp: Json) -> Json:
    req = StartEscrow.model_validate(inp)

    async def run(b: EscrowBackends) -> Json:
        verdict = await b.verify(req)
        if verdict.allow:
            return ok()
        return refused("mandate refused: " + ", ".join(v.rule for v in verdict.violations))

    return await _call(run)


async def escrow_lock(ctx: Ctx, inp: Json) -> Json:
    v = EscrowView.model_validate(inp)

    async def run(b: EscrowBackends) -> Json:
        await b.lock(v.escrow_id, v.buyer_id, v.amount.amount)
        return ok()

    return await _call(run)


async def escrow_reserve(ctx: Ctx, inp: Json) -> Json:
    v = EscrowView.model_validate(inp)

    async def run(b: EscrowBackends) -> Json:
        await b.reservation(v.escrow_id, "reserve", v.listing_id)
        return ok()

    return await _call(run)


async def escrow_ship(ctx: Ctx, inp: Json) -> Json:
    """Simulated carrier. The delay is a durable timer in the workflow; this decides."""
    if random.random() < cfg.ship_failure_rate:
        return refused("shipping failed (simulated carrier)")
    return ok()


async def escrow_release(ctx: Ctx, inp: Json) -> Json:
    v = EscrowView.model_validate(inp)

    async def run(b: EscrowBackends) -> Json:
        await b.settle(v, release=True)
        await b.reservation(v.escrow_id, "confirm")
        return ok()

    return await _call(run)


async def escrow_unreserve(ctx: Ctx, inp: Json) -> Json:
    v = EscrowView.model_validate(inp)

    async def run(b: EscrowBackends) -> Json:
        await b.reservation(v.escrow_id, "release")
        return ok()

    return await _call(run)


async def escrow_refund(ctx: Ctx, inp: Json) -> Json:
    """refunded=True when money had been locked and went back to the buyer."""
    v = EscrowView.model_validate(inp)

    async def run(b: EscrowBackends) -> Json:
        state = await b.settle(v, release=False)
        return ok(refunded=state is FundsState.REFUNDED)

    return await _call(run)


async def escrow_record(ctx: Ctx, inp: Json) -> None:
    """Read model for GET /escrows/{id}, then the live event."""
    view = EscrowView.model_validate(inp["view"])
    async with DaprInvoker() as dapr:
        b = EscrowBackends(dapr, cfg)
        await b.save_view(view)
        if inp.get("topic"):
            await b.publish(inp["topic"], EscrowEvent(escrow=view).model_dump(mode="json"))


async def escrow_publish(ctx: Ctx, inp: Json) -> None:
    async with DaprInvoker() as dapr:
        await EscrowBackends(dapr, cfg).publish(inp["topic"], inp["data"])


async def escrow_notify(ctx: Ctx, inp: Json) -> None:
    """Best effort: a lost email must not undo a deal."""
    view = EscrowView.model_validate(inp)
    subject, html = receipt(view)
    try:
        async with DaprInvoker() as dapr:
            await EscrowBackends(dapr, cfg).email(view.buyer_id, subject, html)
    except Exception as e:  # any failure: log and move on
        log.warning("receipt email for %s not sent: %s", view.escrow_id, type(e).__name__)


ALL = [
    escrow_verify,
    escrow_lock,
    escrow_reserve,
    escrow_ship,
    escrow_release,
    escrow_unreserve,
    escrow_refund,
    escrow_record,
    escrow_publish,
    escrow_notify,
]
