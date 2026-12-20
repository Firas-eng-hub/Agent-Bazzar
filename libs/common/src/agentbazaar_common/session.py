"""Negotiation session schemas shared by negotiation-service, the agents and the gateway."""

from enum import StrEnum
from typing import Self

from pydantic import Field, model_validator

from agentbazaar_common.base import CamelModel, Money
from agentbazaar_common.mandate import Mandate, SignedMandate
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


class NegotiationMode(StrEnum):
    STANDARD = "standard"  # independent sessions, the cheapest deal wins at the end
    STRATEGIC = "strategic"  # the shops compete in one market (ADR 0009)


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
    mandate: SignedMandate  # never shown to the seller
    intent_id: str | None = None
    mode: NegotiationMode = NegotiationMode.STANDARD

    @model_validator(mode="after")
    def _a_market_needs_an_intent(self) -> Self:
        if self.mode is NegotiationMode.STRATEGIC and self.intent_id is None:
            raise ValueError("a strategic session needs its intentId (the market id)")
        return self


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
    intent_id: str | None = None
    mode: NegotiationMode = NegotiationMode.STANDARD


class AgentMove(CamelModel):
    """What an agent returns for its turn. negotiation-service adds session, round and sender."""

    type: MessageType
    price: Money | None = None
    terms: Terms | None = None
    text: str = Field(default="", max_length=2000)


class TurnRequest(CamelModel):
    session: SessionView
    mandate: Mandate | None = None  # only sent to the buyer agent
    # strategic mode: the best firm offer of another shop, as recorded by the market (no shop name)
    best_other: Money | None = None
