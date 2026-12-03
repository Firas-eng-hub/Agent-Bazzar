"""Double-entry ledger rules. Pure logic, no I/O."""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from agentbazaar_common.escrow import FundsState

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


def escrow_account(escrow_id: str) -> str:
    return f"escrow:{escrow_id}"


def shop_account(shop_id: str) -> str:
    return f"shop:{shop_id}"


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


# Escrow money moves: one tx id per step, so every call is idempotent (TR-5, BR-15).
def escrow_tx(escrow_id: str, step: Literal["lock", "release", "refund"]) -> str:
    return f"{escrow_id}:{step}"


def funds_state(escrow_id: str, tx_ids: Iterable[str]) -> FundsState:
    seen = set(tx_ids)
    if escrow_tx(escrow_id, "release") in seen:
        return FundsState.RELEASED
    if escrow_tx(escrow_id, "refund") in seen:
        return FundsState.REFUNDED
    if escrow_tx(escrow_id, "lock") in seen:
        return FundsState.LOCKED
    return FundsState.NONE


Action = Literal["post", "noop", "conflict"]


def settle_action(state: FundsState, target: Literal["release", "refund"]) -> Action:
    """Release and refund exclude each other; repeating either is a no-op.

    Refunding an escrow that never locked money is a no-op too (compensation of a saga
    that failed before LockFunds), but releasing it is a conflict.
    """
    done = FundsState.RELEASED if target == "release" else FundsState.REFUNDED
    if state is done:
        return "noop"
    if state is FundsState.LOCKED:
        return "post"
    if state is FundsState.NONE and target == "refund":
        return "noop"
    return "conflict"
