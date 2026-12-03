from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import Field

from agentbazaar_common.base import Amount, CamelModel, Currency


class MandateConstraints(CamelModel):
    min_ram_gb: int | None = Field(default=None, ge=0)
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


class SignedMandate(CamelModel):
    """The claims plus their Ed25519 JWS (compact form). The JWS is the proof; the claims
    are a readable copy that verifiers must check against the JWS payload."""

    mandate: Mandate
    jws: str


class MandateStatus(StrEnum):
    DRAFT = "DRAFT"  # issued, waiting for the user's approval
    APPROVED = "APPROVED"  # signed: agents may negotiate and escrow may spend it once


class MandateRequest(CamelModel):
    """gateway -> wallet: issue a draft mandate for a new intent (BR-1, BR-3)."""

    user_id: str
    category: str = Field(min_length=1, max_length=32)
    max_amount: Amount = Field(gt=0)
    constraints: MandateConstraints = MandateConstraints()
    ttl_hours: int = Field(default=24, ge=1, le=168)


class MandateOut(CamelModel):
    mandate: Mandate
    status: MandateStatus
    jws: str | None = None  # only once approved


class MandatePublicKey(CamelModel):
    """wallet's mandate verification key (guardrail and escrow fetch it)."""

    alg: Literal["EdDSA"] = "EdDSA"
    public_key_pem: str
