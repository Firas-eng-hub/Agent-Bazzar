"""Pub/sub topics and event payloads (ARCHITECTURE section 7). Payloads are the CloudEvent data."""

from agentbazaar_common.base import CamelModel, Money
from agentbazaar_common.escrow import EscrowView
from agentbazaar_common.guardrail import Violation
from agentbazaar_common.intent import IntentView
from agentbazaar_common.market import MarketView
from agentbazaar_common.negotiation import NegotiationMessage
from agentbazaar_common.session import Party, SessionView

PUBSUB = "pubsub"

NEGOTIATION_STARTED = "negotiation.started"
NEGOTIATION_MESSAGE = "negotiation.message"
NEGOTIATION_AGREED = "negotiation.agreed"
NEGOTIATION_FAILED = "negotiation.failed"
MARKET_BEST_OFFER_CHANGED = "market.best_offer_changed"
MARKET_OFFER_CHANGED = "market.offer_changed"  # any other change: the best offer is the same
MARKET_CLOSED = "market.closed"
GUARDRAIL_VIOLATION = "guardrail.violation"
INTENT_CREATED = "intent.created"
INTENT_UPDATED = "intent.updated"
MANDATE_ISSUED = "mandate.issued"
MANDATE_CONSUMED = "mandate.consumed"
ESCROW_STARTED = "escrow.started"
ESCROW_FUNDS_LOCKED = "escrow.funds_locked"
ESCROW_ITEM_RESERVED = "escrow.item_reserved"
ESCROW_SHIPPED = "escrow.shipped"
ESCROW_COMPLETED = "escrow.completed"
ESCROW_REFUNDED = "escrow.refunded"
ESCROW_FAILED = "escrow.failed"
ESCROW_TOPICS = [
    ESCROW_STARTED,
    ESCROW_FUNDS_LOCKED,
    ESCROW_ITEM_RESERVED,
    ESCROW_SHIPPED,
    ESCROW_COMPLETED,
    ESCROW_REFUNDED,
    ESCROW_FAILED,
]

LIVE_TOPICS = [
    NEGOTIATION_STARTED,
    NEGOTIATION_MESSAGE,
    NEGOTIATION_AGREED,
    NEGOTIATION_FAILED,
    MARKET_BEST_OFFER_CHANGED,
    MARKET_OFFER_CHANGED,
    MARKET_CLOSED,
    GUARDRAIL_VIOLATION,
    INTENT_UPDATED,
    *ESCROW_TOPICS,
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
    best_other: Money | None = None  # strategic mode: the competing offer the sender knew


class MarketEvent(CamelModel):
    """market.*: the market after the change."""

    market: MarketView


class ViolationEvent(CamelModel):
    """guardrail.violation. text is the blocked message's display text (untrusted)."""

    session_id: str
    buyer_id: str
    party: Party
    violations: list[Violation]
    text: str = ""


class IntentEvent(CamelModel):
    """intent.updated: the intent after the change."""

    intent: IntentView


class EscrowEvent(CamelModel):
    """escrow.*: the escrow after the step."""

    escrow: EscrowView


class MandateEvent(CamelModel):
    """mandate.issued / mandate.consumed. No signature: just who and which intent."""

    intent_id: str
    buyer_id: str
    nonce: str
