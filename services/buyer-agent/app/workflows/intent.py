"""The intent workflow (Dapr Workflow, TR-7): one durable run per approved mandate.

find offers -> open up to 3 sessions in parallel (fan-out) -> wait until each one ends
(fan-in on external events raised from negotiation.agreed/failed) -> pick the best deal
-> start the escrow. The workflow body is deterministic and replayed after a crash;
all I/O happens in activities, which are retried.
"""

from datetime import timedelta
from typing import Any

import dapr.ext.workflow as wf
from agentbazaar_common.base import Money
from agentbazaar_common.dapr import DaprInvoker
from agentbazaar_common.escrow import StartEscrow
from agentbazaar_common.events import INTENT_UPDATED, IntentEvent
from agentbazaar_common.intent import IntentStart, IntentStatus, IntentView, Offer
from agentbazaar_common.session import TERMINAL, OpenSession, SessionView

from app.adapters.backends import Backends
from app.config import Settings
from app.domain.selection import best_deal, pick_offers

Json = dict[str, Any]
RETRY = wf.RetryPolicy(
    first_retry_interval=timedelta(seconds=1),
    max_number_of_attempts=5,
    backoff_coefficient=2,
    max_retry_interval=timedelta(seconds=15),
)
_cfg = Settings()
POLL_SECONDS = 15


def ended_event(session_id: str) -> str:
    return f"session-ended-{session_id}"


def _backends() -> Backends:
    return Backends(DaprInvoker(), _cfg)


async def intent_find_offers(ctx: wf.WorkflowActivityContext, inp: Json) -> list[Json]:
    start = IntentStart.model_validate(inp)
    b = _backends()
    async with b.dapr:
        listings, cards, shops = await b.market(start.signed.mandate.category)
    return [
        o.model_dump(mode="json") for o in pick_offers(listings, cards, shops, start.signed.mandate)
    ]


async def intent_open_session(ctx: wf.WorkflowActivityContext, inp: Json) -> None:
    """Idempotent: the session actor returns an already open session unchanged."""
    start, offer = IntentStart.model_validate(inp["start"]), Offer.model_validate(inp["offer"])
    req = OpenSession(
        session_id=offer.session_id,
        listing_id=offer.listing_id,
        listing_title=offer.listing_title,
        category=offer.category,
        list_price=offer.list_price,
        buyer_id=start.buyer_id,
        buyer_app_id=_cfg.app_id,
        shop_id=offer.shop_id,
        seller_app_id=offer.seller_app_id,
        mandate=start.signed,
        intent_id=start.intent_id,
    )
    b = _backends()
    async with b.dapr:
        await b.open_session(req)


async def intent_start_escrow(ctx: wf.WorkflowActivityContext, inp: Json) -> str:
    b = _backends()
    async with b.dapr:
        return (await b.start_escrow(StartEscrow.model_validate(inp))).escrow_id


async def intent_poll_sessions(ctx: wf.WorkflowActivityContext, inp: list[str]) -> list[Json]:
    b = _backends()
    async with b.dapr:
        views = [await b.session(sid) for sid in inp]
    return [v.model_dump(mode="json") for v in views if v is not None]


async def intent_record(ctx: wf.WorkflowActivityContext, inp: Json) -> None:
    """Read model for GET /intents/{id}, then the live event for the UI."""
    view = IntentView.model_validate(inp)
    b = _backends()
    async with b.dapr:
        await b.save_intent(view)
        await b.dapr.publish(
            _cfg.pubsub_name, INTENT_UPDATED, IntentEvent(intent=view).model_dump(mode="json")
        )


def wait_for_ends(ctx: wf.DaprWorkflowContext, offers: list[Offer]) -> Any:
    """Fan-in. Fast path: negotiation.agreed/failed raised as external events. Safety net:
    every POLL_SECONDS the sessions still open are read from negotiation-service, so an
    event lost while this service was down can't leave the intent waiting forever."""
    ids = [o.session_id for o in offers]
    ends = [ctx.wait_for_external_event(ended_event(sid)) for sid in ids]
    all_ended = wf.when_all(ends)  # built once: a pending task may join one composite only
    deadline = ctx.current_utc_datetime + timedelta(minutes=_cfg.negotiation_deadline_minutes)
    results: dict[str, SessionView] = {}
    while True:
        tick = ctx.create_timer(timedelta(seconds=POLL_SECONDS))
        winner = yield wf.when_any([all_ended, tick])
        for sid, task in zip(ids, ends, strict=True):
            if task.is_complete and sid not in results:
                results[sid] = SessionView.model_validate(task.get_result())
        missing = [sid for sid in ids if sid not in results]
        if not missing or ctx.current_utc_datetime >= deadline:
            return list(results.values())
        if winner is tick:
            found = yield ctx.call_activity(intent_poll_sessions, input=missing, retry_policy=RETRY)
            for raw in found:
                view = SessionView.model_validate(raw)
                if view.status in TERMINAL:
                    results[view.session_id] = view


def intent_workflow(ctx: wf.DaprWorkflowContext, inp: Json) -> Any:
    start = IntentStart.model_validate(inp)
    m = start.signed.mandate
    view = IntentView(
        intent_id=start.intent_id,
        buyer_id=start.buyer_id,
        category=m.category,
        max_amount=Money(amount=m.max_amount),
        status=IntentStatus.STARTING,
    )

    def record(**changes: Any) -> Any:
        nonlocal view
        view = view.model_copy(update=changes)
        return ctx.call_activity(
            intent_record, input=view.model_dump(mode="json"), retry_policy=RETRY
        )

    found = yield ctx.call_activity(intent_find_offers, input=inp, retry_policy=RETRY)
    offers = [Offer.model_validate(o) for o in found]
    if not offers:
        yield record(status=IntentStatus.NO_DEAL, reason="no shop has a matching listing")
        return view.model_dump(mode="json")
    try:
        yield wf.when_all(
            [
                ctx.call_activity(
                    intent_open_session,
                    input={"start": inp, "offer": o.model_dump(mode="json")},
                    retry_policy=RETRY,
                )
                for o in offers
            ]
        )
    except wf.TaskFailedError:
        yield record(status=IntentStatus.NO_DEAL, reason="could not open the negotiations")
        return view.model_dump(mode="json")
    yield record(status=IntentStatus.NEGOTIATING, session_ids=[o.session_id for o in offers])

    ended = yield from wait_for_ends(ctx, offers)
    deal = best_deal(ended, offers)
    if deal is None:
        yield record(status=IntentStatus.NO_DEAL, reason="no seller agreed within the mandate")
        return view.model_dump(mode="json")
    escrow = StartEscrow(
        intent_id=start.intent_id, buyer_id=start.buyer_id, deal=deal, signed=start.signed
    )
    escrow_id = yield ctx.call_activity(
        intent_start_escrow, input=escrow.model_dump(mode="json"), retry_policy=RETRY
    )
    yield record(status=IntentStatus.DECIDED, deal=deal, escrow_id=escrow_id)
    return view.model_dump(mode="json")


def register(runtime: wf.WorkflowRuntime, cfg: Settings) -> None:
    global _cfg
    _cfg = cfg
    runtime.register_workflow(intent_workflow)
    for activity in (
        intent_find_offers,
        intent_open_session,
        intent_poll_sessions,
        intent_start_escrow,
        intent_record,
    ):
        runtime.register_activity(activity)
