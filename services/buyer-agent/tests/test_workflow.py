"""Drives the intent workflow generator with a fake context (no Dapr)."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import dapr.ext.workflow as wf
import pytest
from agentbazaar_common.base import Money
from agentbazaar_common.intent import IntentStart
from agentbazaar_common.mandate import SignedMandate
from agentbazaar_common.session import SessionStatus
from app.workflows import intent
from helpers import mandate, view


class Done:
    """A finished task, as the fake context hands them back."""

    def __init__(self, result: Any, is_complete: bool = True) -> None:
        self.result, self.is_complete = result, is_complete

    def get_result(self) -> Any:
        return self.result


class FakeCtx:
    def __init__(self, activities: dict[str, Any], events: dict[str, Any]) -> None:
        self.activities, self.events = activities, events
        self.calls: list[tuple[str, Any]] = []

    def call_activity(self, fn: Any, *, input: Any = None, retry_policy: Any = None) -> Done:
        self.calls.append((fn.__name__, input))
        return Done(self.activities.get(fn.__name__))

    current_utc_datetime = datetime(2026, 12, 1, tzinfo=UTC)

    def wait_for_external_event(self, name: str) -> Done:
        return Done(self.events[name]) if name in self.events else Done(None, is_complete=False)

    def create_timer(self, fire_at: Any) -> Done:
        return Done(None)


def run(ctx: FakeCtx, inp: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(
        wf,
        "when_all",
        lambda ts: Done([t.get_result() for t in ts], all(t.is_complete for t in ts)),
    )
    monkeypatch.setattr(wf, "when_any", lambda ts: Done(next(t for t in ts if t.is_complete)))
    gen = intent.intent_workflow(ctx, inp)  # type: ignore[arg-type]
    value = None
    try:
        while True:
            value = gen.send(value).get_result()
    except StopIteration as stop:
        return stop.value


OFFER = {
    "sessionId": "neg-1-techzone",
    "listingId": "tz-t14",
    "listingTitle": "T14",
    "category": "laptops",
    "listPrice": {"amount": "1490", "currency": "TND"},
    "shopId": "techzone",
    "sellerAppId": "seller-techzone",
    "shopRating": 4.2,
    "deliveryDays": 3,
}
START = IntentStart(
    intent_id="int-1", buyer_id="u42", signed=SignedMandate(mandate=mandate(), jws="a.b.c")
).model_dump(mode="json")


def test_happy_path_opens_sessions_picks_deal_and_starts_escrow(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    agreed = view().model_copy(
        update={
            "session_id": "neg-1-techzone",
            "status": SessionStatus.AGREED,
            "agreed_price": Money(amount=Decimal("1340")),
        }
    )
    ctx = FakeCtx(
        {"intent_find_offers": [OFFER], "intent_start_escrow": "esc-n1"},
        {"session-ended-neg-1-techzone": agreed.model_dump(mode="json")},
    )
    out = run(ctx, START, monkeypatch)
    names = [n for n, _ in ctx.calls]
    assert names == [
        "intent_find_offers",
        "intent_open_session",
        "intent_record",
        "intent_start_escrow",
        "intent_record",
    ]
    assert out["status"] == "DECIDED" and out["escrowId"] == "esc-n1"
    assert Decimal(out["deal"]["price"]["amount"]) == Decimal("1340")
    escrow = ctx.calls[3][1]
    assert escrow["signed"]["jws"] == "a.b.c" and escrow["deal"]["shopId"] == "techzone"


def test_no_agreement_means_no_deal_and_no_escrow(monkeypatch: pytest.MonkeyPatch) -> None:
    failed = view().model_copy(
        update={"session_id": "neg-1-techzone", "status": SessionStatus.FAILED}
    )
    ctx = FakeCtx(
        {"intent_find_offers": [OFFER]},
        {"session-ended-neg-1-techzone": failed.model_dump(mode="json")},
    )
    out = run(ctx, START, monkeypatch)
    assert out["status"] == "NO_DEAL"
    assert "intent_start_escrow" not in [n for n, _ in ctx.calls]


def test_no_matching_listing(monkeypatch: pytest.MonkeyPatch) -> None:
    ctx = FakeCtx({"intent_find_offers": []}, {})
    assert run(ctx, START, monkeypatch)["status"] == "NO_DEAL"


def test_lost_event_is_caught_by_polling(monkeypatch: pytest.MonkeyPatch) -> None:
    agreed = view().model_copy(
        update={
            "session_id": "neg-1-techzone",
            "status": SessionStatus.AGREED,
            "agreed_price": Money(amount=Decimal("1300")),
        }
    )
    ctx = FakeCtx(
        {
            "intent_find_offers": [OFFER],
            "intent_poll_sessions": [agreed.model_dump(mode="json")],
            "intent_start_escrow": "esc-n1",
        },
        {},  # the negotiation.agreed event never arrives
    )
    out = run(ctx, START, monkeypatch)
    assert "intent_poll_sessions" in [n for n, _ in ctx.calls]
    assert out["status"] == "DECIDED"


def test_strategic_mode_opens_the_market_before_the_sessions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    failed = view().model_copy(
        update={"session_id": "neg-1-techzone", "status": SessionStatus.FAILED}
    )
    ctx = FakeCtx(
        {"intent_find_offers": [OFFER]},
        {"session-ended-neg-1-techzone": failed.model_dump(mode="json")},
    )
    out = run(ctx, START | {"mode": "strategic"}, monkeypatch)
    assert [n for n, _ in ctx.calls][1:3] == ["intent_open_market", "intent_open_session"]
    assert ctx.calls[1][1]["marketId"] == "int-1"
    assert ctx.calls[1][1]["sessions"] == {"neg-1-techzone": "techzone"}
    assert out["mode"] == "strategic"
