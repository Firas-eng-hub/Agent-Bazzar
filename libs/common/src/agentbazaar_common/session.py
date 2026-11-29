"""Negotiation session schemas shared by negotiation-service, the agents and the gateway."""

from enum import StrEnum

from pydantic import Field

from agentbazaar_common.base import CamelModel, Money
from agentbazaar_common.mandate import Mandate
from agentbazaar_common.negotiation import MessageType, NegotiationMessage, Terms


class Party(StrEnum):
    BUYER = "buyer"
    SELLER = "seller"


class SessionStatus(StrEnum):
    BUYER_TURN = "BUYER_TURN"
    SELLER_TURN = "SELLER_TURN"
    AGREED = "AGREED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"


TERMINAL = {SessionStatus.AGREED, SessionStatus.FAILED, SessionStatus.BLOCKED}


class OpenSession(CamelModel):
    """Sent by the buyer agent to negotiation-service to start one session."""

    session_id: str = Field(pattern=r"^neg-[a-z0-9-]{4,60}$")
    listing_id: str
    listing_title: str
    category: str
    list_price: Money
    buyer_id: str
    buyer_app_id: str
    shop_id: str
    seller_app_id: str
    mandate: Mandate  # never shown to the seller


class SessionView(CamelModel):
    """What both agents and the UI see. No mandate, no floor price."""

    session_id: str
    listing_id: str
    listing_title: str
    category: str
    list_price: Money
    buyer_id: str
    shop_id: str
    status: SessionStatus
    round: int
    final_turn: bool = False  # buyer may only ACCEPT or REJECT
    messages: list[NegotiationMessage] = []
    agreed_price: Money | None = None
    reason: str | None = None


class AgentMove(CamelModel):
    """What an agent returns for its turn. negotiation-service adds session, round and sender."""

    type: MessageType
    price: Money | None = None
    terms: Terms | None = None
    text: str = Field(default="", max_length=2000)


class StartNegotiation(CamelModel):
    """gateway -> buyer-agent: negotiate one listing under a mandate (M2: one seller)."""

    listing_id: str
    mandate: Mandate


class TurnRequest(CamelModel):
    session: SessionView
    mandate: Mandate | None = None  # only sent to the buyer agent
