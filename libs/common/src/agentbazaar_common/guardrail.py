"""Guardrail check request/verdict (guardrail-service API)."""

from agentbazaar_common.base import CamelModel
from agentbazaar_common.mandate import SignedMandate
from agentbazaar_common.negotiation import NegotiationMessage
from agentbazaar_common.session import Party


class CheckRequest(CamelModel):
    session_id: str
    buyer_id: str
    category: str
    party: Party
    message: NegotiationMessage
    mandate: SignedMandate


class Violation(CamelModel):
    rule: str  # e.g. "price_above_mandate", "prompt_injection"
    detail: str


class Verdict(CamelModel):
    allow: bool
    violations: list[Violation] = []
