"""The escrow saga as a Dapr Workflow (TR-7). The body is deterministic and is replayed
after a crash; side effects live in the activities (app/workflows/activities.py).
"""

from collections.abc import Generator
from datetime import timedelta
from typing import Any

import dapr.ext.workflow as wf
from agentbazaar_common.escrow import EscrowStep, EscrowView, StartEscrow
from agentbazaar_common.events import ESCROW_STARTED, MANDATE_CONSUMED, MandateEvent

from app.config import Settings
from app.domain.saga import TOPIC_AFTER, end_topic, failed, initial_view, succeeded
from app.workflows import activities as act

Json = dict[str, Any]
S = EscrowStep
RETRY = wf.RetryPolicy(
    first_retry_interval=timedelta(seconds=1),
    max_number_of_attempts=5,
    backoff_coefficient=2,
    max_retry_interval=timedelta(seconds=15),
)
# Compensation must not give up early: the buyer's money is at stake.
COMPENSATE = wf.RetryPolicy(
    first_retry_interval=timedelta(seconds=2),
    max_number_of_attempts=12,
    backoff_coefficient=2,
    max_retry_interval=timedelta(minutes=1),
)
STEPS = [
    (S.VERIFY, act.escrow_verify),
    (S.LOCK, act.escrow_lock),
    (S.RESERVE, act.escrow_reserve),
    (S.SHIP, act.escrow_ship),
    (S.RELEASE, act.escrow_release),
]


def escrow_workflow(ctx: wf.DaprWorkflowContext, inp: Json) -> Generator[Any, Any, Json]:
    req = StartEscrow.model_validate(inp)
    view = initial_view(ctx.instance_id, req)

    def record(v: EscrowView, topic: str | None) -> Any:
        payload = {"view": v.model_dump(mode="json"), "topic": topic}
        return ctx.call_activity(act.escrow_record, input=payload, retry_policy=RETRY)

    def attempt(activity: Any, payload: Json) -> Generator[Any, Any, Json]:
        try:
            out: Json = yield ctx.call_activity(activity, input=payload, retry_policy=RETRY)
        except wf.TaskFailedError:
            out = {"ok": False, "reason": f"{activity.__name__} kept failing"}
        return out

    def compensate(v: EscrowView, upto: int) -> Generator[Any, Any, bool]:
        """Undo what may have happened up to step index upto (no-ops when nothing did)."""
        payload = v.model_dump(mode="json")
        if upto >= 2:
            yield ctx.call_activity(act.escrow_unreserve, input=payload, retry_policy=COMPENSATE)
        if upto >= 1:
            out = yield ctx.call_activity(act.escrow_refund, input=payload, retry_policy=COMPENSATE)
            return bool(out["refunded"])
        return False

    yield record(view, ESCROW_STARTED)
    for i, (step, activity) in enumerate(STEPS):
        if step is S.SHIP:
            yield ctx.create_timer(timedelta(seconds=act.cfg.ship_seconds))
        out = yield from attempt(
            activity, inp if step is S.VERIFY else view.model_dump(mode="json")
        )
        if not out["ok"]:
            refunded = yield from compensate(view, i)
            view = failed(view, step, str(out["reason"]), refunded)
            yield record(view, end_topic(view))
            if refunded:
                yield ctx.call_activity(act.escrow_notify, input=view.model_dump(mode="json"))
            return view.model_dump(mode="json")
        view = succeeded(view, step)
        topic = TOPIC_AFTER[step]
        if topic:
            yield record(view, topic)
        if step is S.LOCK:  # the mandate is spent (BR-4)
            m = req.signed.mandate
            event = MandateEvent(intent_id=m.intent_id, buyer_id=m.sub, nonce=m.nonce)
            data = {"topic": MANDATE_CONSUMED, "data": event.model_dump(mode="json")}
            yield ctx.call_activity(act.escrow_publish, input=data, retry_policy=RETRY)
    yield ctx.call_activity(act.escrow_notify, input=view.model_dump(mode="json"))
    return view.model_dump(mode="json")


def register(runtime: wf.WorkflowRuntime, cfg: Settings) -> None:
    act.cfg = cfg
    runtime.register_workflow(escrow_workflow)
    for activity in act.ALL:
        runtime.register_activity(activity)
