from datetime import datetime

from pydantic import Field

from agentbazaar_common.base import CamelModel, Money, SignedAmount


class Credentials(CamelModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class VerifiedUser(CamelModel):
    user_id: str
    name: str


class UserOut(CamelModel):
    user_id: str
    name: str
    email: str


class LedgerEntryOut(CamelModel):
    tx_id: str
    amount: SignedAmount  # negative = debit, positive = credit
    memo: str
    created_at: datetime


class WalletOut(CamelModel):
    user_id: str
    balance: Money
    entries: list[LedgerEntryOut]
