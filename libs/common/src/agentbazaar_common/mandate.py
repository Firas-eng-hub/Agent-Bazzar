from datetime import date

from agentbazaar_common.base import Amount, CamelModel, Currency


class MandateConstraints(CamelModel):
    min_ram_gb: int | None = None
    deliver_by: date | None = None


class Mandate(CamelModel):
    """AP2-style spending mandate claims (ARCHITECTURE section 6), signed by wallet-service."""

    sub: str
    intent_id: str
    max_amount: Amount
    currency: Currency = "TND"
    category: str
    constraints: MandateConstraints = MandateConstraints()
    exp: int  # unix seconds
    nonce: str
