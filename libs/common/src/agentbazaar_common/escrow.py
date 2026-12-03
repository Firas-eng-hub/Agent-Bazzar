"""Escrow saga schemas (escrow-service) and the money/stock calls it makes."""

from enum import StrEnum

from agentbazaar_common.base import Amount, CamelModel, Money
from agentbazaar_common.intent import Deal
from agentbazaar_common.mandate import SignedMandate


def escrow_id_for(nonce: str) -> str:
    """One escrow per mandate (BR-4): the id comes from the mandate's nonce."""
    return f"esc-{nonce}"


class StartEscrow(CamelModel):
    """buyer-agent -> escrow-service."""

    intent_id: str
    buyer_id: str
    deal: Deal
    signed: SignedMandate


class EscrowStep(StrEnum):
    VERIFY = "VERIFY"
    LOCK = "LOCK"
    RESERVE = "RESERVE"
    SHIP = "SHIP"
    RELEASE = "RELEASE"


class EscrowStatus(StrEnum):
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"  # seller paid
    REFUNDED = "REFUNDED"  # money was locked, then given back (compensation)
    FAILED = "FAILED"  # stopped before any money moved


class EscrowView(CamelModel):
    escrow_id: str
    intent_id: str
    buyer_id: str
    shop_id: str
    listing_id: str
    listing_title: str
    amount: Money
    status: EscrowStatus = EscrowStatus.RUNNING
    done: list[EscrowStep] = []  # steps that succeeded, in order
    failed_step: EscrowStep | None = None
    reason: str | None = None


class FundsLock(CamelModel):
    """escrow -> wallet: move amount from the buyer into escrow:<escrowId> (idempotent)."""

    escrow_id: str
    user_id: str
    amount: Amount


class FundsSettle(CamelModel):
    """escrow -> wallet: pay the shop (release) or give the money back (refund)."""

    escrow_id: str
    user_id: str
    shop_id: str


class FundsState(StrEnum):
    NONE = "NONE"
    LOCKED = "LOCKED"
    RELEASED = "RELEASED"
    REFUNDED = "REFUNDED"


class FundsOut(CamelModel):
    escrow_id: str
    state: FundsState
    amount: Money


class ReservationIn(CamelModel):
    """escrow -> catalog: hold one unit of a listing (idempotent by escrowId)."""

    escrow_id: str
    listing_id: str


class ReservationState(StrEnum):
    NONE = "NONE"
    RESERVED = "RESERVED"
    RELEASED = "RELEASED"
    SOLD = "SOLD"


class ReservationOut(CamelModel):
    escrow_id: str
    listing_id: str | None = None
    state: ReservationState


class MandateCheck(CamelModel):
    """escrow -> guardrail: final verification of the mandate before money moves."""

    signed: SignedMandate
    buyer_id: str
    category: str
    amount: Amount
