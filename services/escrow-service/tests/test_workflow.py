"""Drives the saga generator with a fake context: happy path and every compensation."""

from typing import Any

import dapr.ext.workflow as wf
import pytest
from app.workflows.escrow import escrow_workflow
from helpers import start


class Done:
    def __init__(self, result: Any = None, error: bool = False) -> None:
        self.result, self.error = result, error

    def get_result(self) -> Any:
        return self.result


class FakeCtx:
    instance_id = "esc-n1"

    def __init__(self, outcomes: dict[str, Any]) -> None:
        self.outcomes = outcomes
        self.calls: list[str] = []
        self.topics: list[str] = []

    def call_activity(self, fn: Any, *, input: Any = None, retry_policy: Any = None) -> Done:
        name = fn.__name__
        self.calls.append(name)
        if name == "escrow_record" and input["topic"]:
            self.topics.append(input["topic"])
        out = self.outcomes.get(name, {"ok": True, "reason": None, "refunded": True})
        return Done(error=True) if out == "crash" else Done(out)

    def create_timer(self, fire_at: Any) -> Done:
        return Done()


def crash() -> wf.TaskFailedError:
    """What the runtime raises once an activity has used up its retries."""
    err = wf.TaskFailedError.__new__(wf.TaskFailedError)
    Exception.__init__(err, "boom")
    return err


def run(ctx: FakeCtx) -> dict[str, Any]:
    gen = escrow_workflow(ctx, start().model_dump(mode="json"))  # type: ignore[arg-type]
    value = None
    try:
        while True:
            task = gen.send(value)
            while isinstance(task, Done) and task.error:
                task = gen.throw(crash())
            value = task.get_result()
    except StopIteration as stop:
        out: dict[str, Any] = stop.value
        return out


def no(reason: str = "nope") -> dict[str, Any]:
    return {"ok": False, "reason": reason}


def test_happy_path_pays_the_shop_and_emails() -> None:
    ctx = FakeCtx({})
    out = run(ctx)
    assert out["status"] == "COMPLETED"
    assert out["done"] == ["VERIFY", "LOCK", "RESERVE", "SHIP", "RELEASE"]
    assert ctx.topics == [
        "escrow.started",
        "escrow.funds_locked",
        "escrow.item_reserved",
        "escrow.shipped",
        "escrow.completed",
    ]
    assert "escrow_refund" not in ctx.calls and ctx.calls[-1] == "escrow_notify"


def test_refused_mandate_moves_no_money() -> None:
    ctx = FakeCtx({"escrow_verify": no("mandate refused: mandate_signature")})
    out = run(ctx)
    assert out["status"] == "FAILED" and out["failedStep"] == "VERIFY"
    assert "escrow_lock" not in ctx.calls and "escrow_refund" not in ctx.calls
    assert ctx.topics[-1] == "escrow.failed"


def test_insufficient_funds_fails_without_refund() -> None:
    ctx = FakeCtx({"escrow_lock": no(), "escrow_refund": {"ok": True, "refunded": False}})
    out = run(ctx)
    assert out["status"] == "FAILED" and out["failedStep"] == "LOCK"
    assert "escrow_unreserve" not in ctx.calls


@pytest.mark.parametrize("step", ["escrow_reserve", "escrow_ship"])
def test_failure_after_lock_unreserves_and_refunds(step: str) -> None:
    ctx = FakeCtx({step: no("out of stock")})
    out = run(ctx)
    assert out["status"] == "REFUNDED"
    assert [c for c in ctx.calls if c in {"escrow_unreserve", "escrow_refund"}] == [
        "escrow_unreserve",
        "escrow_refund",
    ]
    assert ctx.topics[-1] == "escrow.refunded" and ctx.calls[-1] == "escrow_notify"


def test_activity_that_keeps_crashing_is_compensated() -> None:
    ctx = FakeCtx({"escrow_reserve": "crash"})
    out = run(ctx)
    assert out["status"] == "REFUNDED" and "kept failing" in out["reason"]
