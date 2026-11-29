"""Double-entry ledger rules. Pure logic, no I/O."""

from dataclasses import dataclass
from decimal import Decimal

MILLIME = Decimal("0.001")


class LedgerError(ValueError):
    pass


class InsufficientFunds(LedgerError):
    pass


@dataclass(frozen=True)
class Posting:
    account_id: str
    amount: Decimal  # negative = debit, positive = credit


def user_account(user_id: str) -> str:
    return f"user:{user_id}"


def is_system_account(account_id: str) -> bool:
    return account_id.startswith("system:")


def transfer(source: str, target: str, amount: Decimal) -> list[Posting]:
    """Build the two postings of a transfer. They always sum to zero."""
    if amount <= 0:
        raise LedgerError("amount must be positive")
    if amount != amount.quantize(MILLIME):
        raise LedgerError("amount has more than 3 decimals")
    if source == target:
        raise LedgerError("source and target must differ")
    return [Posting(source, -amount), Posting(target, amount)]


def check_balanced(postings: list[Posting]) -> None:
    if sum((p.amount for p in postings), Decimal(0)) != 0:
        raise LedgerError("postings do not balance")


def check_can_debit(account_id: str, balance: Decimal, amount: Decimal) -> None:
    """A user balance can never go negative (BR-18). System accounts may."""
    if not is_system_account(account_id) and balance - amount < 0:
        raise InsufficientFunds(f"{account_id} has {balance}, needs {amount}")
