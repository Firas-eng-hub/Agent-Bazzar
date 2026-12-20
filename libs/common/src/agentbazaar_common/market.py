"""The strategic market of one purchase (ADR 0009), shared by negotiation-service, the buyer
agent, the gateway and the UI. Nothing here carries a floor price or the buyer's estimate of it."""

from enum import StrEnum

from pydantic import Field

from agentbazaar_common.base import Amount, CamelModel
from agentbazaar_common.session import Party


class MarketStatus(StrEnum):
    OPEN = "OPEN"
    WON = "WON"
    NO_DEAL = "NO_DEAL"


class FirmOffer(CamelModel):
    """A shop's price, binding until expires_at (epoch seconds)."""

    session_id: str
    shop_id: str
    price: Amount
    round: int
    expires_at: float

    def valid(self, now: float) -> bool:
        return now < self.expires_at


class Win(CamelModel):
    session_id: str
    price: Amount
    accepted_by: Party


class OpenMarket(CamelModel):
    """Sent by the buyer workflow before it opens the sessions."""

    market_id: str = Field(pattern=r"^[a-z0-9-]{4,60}$")  # the intent id
    buyer_id: str
    sessions: dict[str, str] = Field(min_length=1, max_length=3)  # session id -> shop id


class MarketView(CamelModel):
    """What the buyer and the UI see."""

    market_id: str
    buyer_id: str
    status: MarketStatus
    offers: list[FirmOffer] = []  # still valid, cheapest first
    win: Win | None = None
    revision: int = 0  # grows with every change: a reader can ignore a late event
