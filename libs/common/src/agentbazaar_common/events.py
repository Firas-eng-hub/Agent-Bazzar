"""Pub/sub topics and event payloads (ARCHITECTURE section 7). Payloads are the CloudEvent data."""

from agentbazaar_common.base import CamelModel
from agentbazaar_common.guardrail import Violation
from agentbazaar_common.negotiation import NegotiationMessage
from agentbazaar_common.session import Party, SessionView

PUBSUB = "pubsub"

NEGOTIATION_STARTED = "negotiation.started"
NEGOTIATION_MESSAGE = "negotiation.message"
NEGOTIATION_AGREED = "negotiation.agreed"
NEGOTIATION_FAILED = "negotiation.failed"
GUARDRAIL_VIOLATION = "guardrail.violation"

LIVE_TOPICS = [
    NEGOTIATION_STARTED,
    NEGOTIATION_MESSAGE,
    NEGOTIATION_AGREED,
    NEGOTIATION_FAILED,
    GUARDRAIL_VIOLATION,
]


class SessionEvent(CamelModel):
    """negotiation.started / .agreed / .failed: the session after the change."""

    session: SessionView


class MessageEvent(CamelModel):
    """negotiation.message: one accepted protocol message."""

    session_id: str
    buyer_id: str
    shop_id: str
    message: NegotiationMessage


class ViolationEvent(CamelModel):
    """guardrail.violation. text is the blocked message's display text (untrusted)."""

    session_id: str
    buyer_id: str
    party: Party
    violations: list[Violation]
    text: str = ""
