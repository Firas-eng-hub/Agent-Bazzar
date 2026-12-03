from decimal import Decimal

import pytest
from app.domain import ledger


def test_transfer_postings_balance() -> None:
    postings = ledger.transfer("user:a", "user:b", Decimal("12.500"))
    ledger.check_balanced(postings)
    assert [p.amount for p in postings] == [Decimal("-12.500"), Decimal("12.500")]


@pytest.mark.parametrize("amount", ["0", "-5", "1.0001"])
def test_transfer_rejects_bad_amounts(amount: str) -> None:
    with pytest.raises(ledger.LedgerError):
        ledger.transfer("user:a", "user:b", Decimal(amount))


def test_transfer_to_self_is_rejected() -> None:
    with pytest.raises(ledger.LedgerError):
        ledger.transfer("user:a", "user:a", Decimal("1"))


def test_unbalanced_postings_are_rejected() -> None:
    with pytest.raises(ledger.LedgerError):
        ledger.check_balanced([ledger.Posting("user:a", Decimal("-1"))])


def test_user_balance_cannot_go_negative() -> None:
    with pytest.raises(ledger.InsufficientFunds):
        ledger.check_can_debit("user:a", Decimal("10"), Decimal("10.001"))
    ledger.check_can_debit("user:a", Decimal("10"), Decimal("10"))


def test_system_account_may_go_negative() -> None:
    ledger.check_can_debit("system:mint", Decimal("0"), Decimal("1000"))


def test_funds_state_and_settle_rules() -> None:
    from agentbazaar_common.escrow import FundsState as F
    from app.domain.ledger import funds_state, settle_action

    assert funds_state("e", []) is F.NONE
    assert funds_state("e", ["e:lock"]) is F.LOCKED
    assert funds_state("e", ["e:lock", "e:refund"]) is F.REFUNDED
    assert funds_state("e", ["e:lock", "e:release"]) is F.RELEASED
    assert settle_action(F.LOCKED, "release") == "post"
    assert settle_action(F.RELEASED, "release") == "noop"
    assert settle_action(F.REFUNDED, "release") == "conflict"
    assert settle_action(F.NONE, "release") == "conflict"
    assert settle_action(F.NONE, "refund") == "noop"
    assert settle_action(F.RELEASED, "refund") == "conflict"
