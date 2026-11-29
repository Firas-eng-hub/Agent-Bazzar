from enum import StrEnum
from typing import Self

from pydantic import Field, model_validator

from agentbazaar_common.base import CamelModel, Money

MAX_ROUNDS = 6


class MessageType(StrEnum):
    OFFER = "OFFER"
    COUNTER = "COUNTER"
    ACCEPT = "ACCEPT"
    REJECT = "REJECT"
    QUESTION = "QUESTION"


PRICED_TYPES = {MessageType.OFFER, MessageType.COUNTER, MessageType.ACCEPT}


class Terms(CamelModel):
    delivery_days: int | None = Field(default=None, ge=0)
    warranty_months: int | None = Field(default=None, ge=0)


class NegotiationMessage(CamelModel):
    """Protocol message (ARCHITECTURE section 5).

    Only type, price and terms are binding. text is display-only and is
    scanned for prompt injection; never base a decision on it.
    """

    session_id: str
    round: int = Field(ge=1, le=MAX_ROUNDS)
    sender: str = Field(alias="from")
    type: MessageType
    price: Money | None = None
    terms: Terms | None = None
    text: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def _priced_types_need_price(self) -> Self:
        if self.type in PRICED_TYPES and self.price is None:
            raise ValueError(f"{self.type} requires a price")
        return self
