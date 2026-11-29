from pydantic import Field

from agentbazaar_common.base import CamelModel, Money

SpecValue = str | int | float | bool


class ShopOut(CamelModel):
    id: str
    name: str
    rating: float = Field(ge=0, le=5)
    delivery_days: int = Field(ge=0)


class ListingOut(CamelModel):
    """Public view of a listing. The shop's floor price is deliberately absent."""

    id: str
    shop_id: str
    title: str
    category: str
    specs: dict[str, SpecValue]
    price: Money
    stock: int = Field(ge=0)


class AgentCard(CamelModel):
    """A2A-style card for a seller agent (ARCHITECTURE section 5)."""

    agent_id: str
    shop: str
    categories: list[str]
    endpoint: str  # Dapr app-id of the seller-agent deployment
    persona: str
    rating: float = Field(ge=0, le=5)
