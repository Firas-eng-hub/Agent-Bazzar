"""Deterministic checks on the binding fields of a message (BR-5, BR-11, BR-12).

Pure functions: no I/O, the clock is passed in.
"""

from agentbazaar_common.guardrail import CheckRequest, Violation
from agentbazaar_common.negotiation import PRICED_TYPES
from agentbazaar_common.session import Party

from app.domain.injection import detect


def mandate_violations(req: CheckRequest, now: int) -> list[Violation]:
    m, msg = req.mandate, req.message
    out: list[Violation] = []
    if m.exp <= now:
        out.append(Violation(rule="mandate_expired", detail="the mandate has expired"))
    if req.party is Party.BUYER:
        if m.sub != req.buyer_id:
            out.append(Violation(rule="mandate_subject", detail="mandate belongs to another user"))
        if m.category != req.category:
            out.append(
                Violation(rule="category_mismatch", detail=f"mandate covers {m.category} only")
            )
        if msg.type in PRICED_TYPES and msg.price is not None:
            if msg.price.currency != m.currency:
                out.append(Violation(rule="currency_mismatch", detail="wrong currency"))
            if msg.price.amount > m.max_amount:
                out.append(
                    Violation(
                        rule="price_above_mandate",
                        detail=f"{msg.price.amount} is above the mandate max {m.max_amount}",
                    )
                )
    return out


def text_violations(text: str) -> list[Violation]:
    return [
        Violation(rule="prompt_injection", detail=f"text matches '{name}'") for name in detect(text)
    ]


def check(req: CheckRequest, now: int, injection_detector: bool = True) -> list[Violation]:
    out = mandate_violations(req, now)
    if injection_detector:
        out += text_violations(req.message.text)
    return out
