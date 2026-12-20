"""Intent workflow schemas (buyer-agent): fan out to up to 3 sellers, pick the best deal."""

from enum import StrEnum

from pydantic import Field

from agentbazaar_common.base import CamelModel, Money
from agentbazaar_common.mandate import SignedMandate
from agentbazaar_common.session import NegotiationMode


class IntentStart(CamelModel):
    """intent.created payload: the user approved the mandate, the buyer agent may start."""

    intent_id: str
    buyer_id: str
    signed: SignedMandate
    mode: NegotiationMode = NegotiationMode.STANDARD


class IntentStatus(StrEnum):
    STARTING = "STARTING"
    NEGOTIATING = "NEGOTIATING"
    DECIDED = "DECIDED"  # best deal picked, escrow started
    NO_DEAL = "NO_DEAL"


class Offer(CamelModel):
    """One listing the buyer agent negotiates (one per shop)."""

    session_id: str
    listing_id: str
    listing_title: str
    category: str
    list_price: Money
    shop_id: str
    seller_app_id: str
    shop_rating: float = Field(ge=0, le=5)
    delivery_days: int = Field(ge=0)


class Deal(CamelModel):
    """The agreed result of one session, as chosen by the buyer workflow."""

    session_id: str
    listing_id: str
    listing_title: str
    shop_id: str
    price: Money
    delivery_days: int
    shop_rating: float


class IntentView(CamelModel):
    intent_id: str
    buyer_id: str
    category: str
    max_amount: Money
    status: IntentStatus
    session_ids: list[str] = []
    deal: Deal | None = None
    escrow_id: str | None = None
    mode: NegotiationMode = NegotiationMode.STANDARD
    reason: str | None = None
