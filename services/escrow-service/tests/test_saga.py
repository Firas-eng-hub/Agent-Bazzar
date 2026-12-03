from agentbazaar_common.escrow import EscrowStatus, EscrowStep
from app.domain.saga import failed, initial_view, receipt, succeeded
from helpers import start


def test_steps_accumulate_and_release_completes() -> None:
    v = initial_view("esc-n1", start())
    assert v.status is EscrowStatus.RUNNING and v.amount.amount == 1340
    for step in EscrowStep:
        v = succeeded(v, step)
    assert v.status is EscrowStatus.COMPLETED and len(v.done) == 5
    assert succeeded(v, EscrowStep.LOCK).done == v.done  # replay-safe


def test_failure_status_depends_on_refund() -> None:
    v = initial_view("esc-n1", start())
    assert failed(v, EscrowStep.LOCK, "x", refunded=False).status is EscrowStatus.FAILED
    assert failed(v, EscrowStep.SHIP, "x", refunded=True).status is EscrowStatus.REFUNDED


def test_receipt_mentions_item_and_amount() -> None:
    v = succeeded(initial_view("esc-n1", start()), EscrowStep.RELEASE)
    subject, body = receipt(v)
    assert "Latitude" in subject and "1340" in subject and "esc-n1" in body
