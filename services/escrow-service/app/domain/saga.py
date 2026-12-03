"""Escrow saga bookkeeping (BR-13, BR-14). Pure: views in, views out.

VerifyMandate -> LockFunds -> ReserveItem -> Ship -> ReleaseFunds -> COMPLETED
A failure before LockFunds ends FAILED (no money moved); after it, the saga compensates
(unreserve, refund) and ends REFUNDED.
"""

from agentbazaar_common.escrow import EscrowStatus, EscrowStep, EscrowView, StartEscrow
from agentbazaar_common.events import (
    ESCROW_COMPLETED,
    ESCROW_FAILED,
    ESCROW_FUNDS_LOCKED,
    ESCROW_ITEM_RESERVED,
    ESCROW_REFUNDED,
    ESCROW_SHIPPED,
)

S = EscrowStep
TOPIC_AFTER: dict[EscrowStep, str | None] = {
    S.VERIFY: None,
    S.LOCK: ESCROW_FUNDS_LOCKED,
    S.RESERVE: ESCROW_ITEM_RESERVED,
    S.SHIP: ESCROW_SHIPPED,
    S.RELEASE: ESCROW_COMPLETED,
}


def initial_view(escrow_id: str, req: StartEscrow) -> EscrowView:
    return EscrowView(
        escrow_id=escrow_id,
        intent_id=req.intent_id,
        buyer_id=req.buyer_id,
        shop_id=req.deal.shop_id,
        listing_id=req.deal.listing_id,
        listing_title=req.deal.listing_title,
        amount=req.deal.price,
    )


def succeeded(view: EscrowView, step: EscrowStep) -> EscrowView:
    done = view.done if step in view.done else [*view.done, step]
    status = EscrowStatus.COMPLETED if step is S.RELEASE else view.status
    return view.model_copy(update={"done": done, "status": status})


def failed(view: EscrowView, step: EscrowStep, reason: str, refunded: bool) -> EscrowView:
    """Call after compensation has run. refunded: locked money went back to the buyer."""
    status = EscrowStatus.REFUNDED if refunded else EscrowStatus.FAILED
    return view.model_copy(update={"status": status, "failed_step": step, "reason": reason})


def end_topic(view: EscrowView) -> str:
    return ESCROW_REFUNDED if view.status is EscrowStatus.REFUNDED else ESCROW_FAILED


def receipt(view: EscrowView) -> tuple[str, str]:
    """Email subject and HTML body for the buyer (BR-17)."""
    amount = f"{view.amount.amount} {view.amount.currency}"
    if view.status is EscrowStatus.COMPLETED:
        subject = f"Deal done: {view.listing_title} for {amount}"
        body = f"Your agent bought <b>{view.listing_title}</b> for <b>{amount}</b>."
    else:
        subject = f"Refunded: {view.listing_title}"
        body = f"The purchase of {view.listing_title} failed ({view.reason}). {amount} refunded."
    return subject, f"<p>{body}</p><p>Escrow {view.escrow_id}</p><p>AgentBazaar</p>"
