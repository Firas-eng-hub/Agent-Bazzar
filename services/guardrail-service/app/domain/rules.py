"""Deterministic checks on the binding fields of a message and on mandates
(BR-2, BR-4, BR-5, BR-11, BR-12). Pure functions: no I/O, the clock is passed in.
"""

from agentbazaar_common.base import Money
from agentbazaar_common.escrow import MandateCheck
from agentbazaar_common.guardrail import CheckRequest, Violation
from agentbazaar_common.mandate import Mandate
from agentbazaar_common.negotiation import PRICED_TYPES
from agentbazaar_common.session import Party

from app.domain.injection import detect


def expiry_violations(m: Mandate, now: int) -> list[Violation]:
    if m.exp <= now:
        return [Violation(rule="mandate_expired", detail="the mandate has expired")]
    return []


def spend_violations(
    m: Mandate, buyer_id: str, category: str, price: Money | None
) -> list[Violation]:
    """May this buyer pay this price for this category under this mandate?"""
    out: list[Violation] = []
    if m.sub != buyer_id:
        out.append(Violation(rule="mandate_subject", detail="mandate belongs to another user"))
    if m.category != category:
        out.append(Violation(rule="category_mismatch", detail=f"mandate covers {m.category} only"))
    if price is not None:
        if price.currency != m.currency:
            out.append(Violation(rule="currency_mismatch", detail="wrong currency"))
        if price.amount > m.max_amount:
            out.append(
                Violation(
                    rule="price_above_mandate",
                    detail=f"{price.amount} is above the mandate max {m.max_amount}",
                )
            )
    return out


def signature_violations(error: str | None) -> list[Violation]:
    return [Violation(rule="mandate_signature", detail=error)] if error else []


def mandate_violations(req: CheckRequest, now: int) -> list[Violation]:
    m, msg = req.mandate.mandate, req.message
    out = expiry_violations(m, now)
    if req.party is Party.BUYER:
        price = msg.price if msg.type in PRICED_TYPES else None
        out += spend_violations(m, req.buyer_id, req.category, price)
    return out


def text_violations(text: str) -> list[Violation]:
    return [
        Violation(rule="prompt_injection", detail=f"text matches '{name}'") for name in detect(text)
    ]


def check(
    req: CheckRequest,
    now: int,
    injection_detector: bool = True,
    signature_error: str | None = None,
) -> list[Violation]:
    out = signature_violations(signature_error) + mandate_violations(req, now)
    if injection_detector:
        out += text_violations(req.message.text)
    return out


def verify_spend(req: MandateCheck, now: int, signature_error: str | None) -> list[Violation]:
    """Escrow's final check before money moves."""
    m = req.signed.mandate
    price = Money(amount=req.amount, currency=m.currency)
    return (
        signature_violations(signature_error)
        + expiry_violations(m, now)
        + spend_violations(m, req.buyer_id, req.category, price)
    )
