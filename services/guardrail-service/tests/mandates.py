"""Test helper: a throwaway Ed25519 key that signs mandates like wallet-service does."""

from decimal import Decimal

import jwt
from agentbazaar_common.mandate import Mandate, SignedMandate
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

KEY = Ed25519PrivateKey.generate()
OTHER_KEY = Ed25519PrivateKey.generate()


def mandate(exp: int, **over: object) -> Mandate:
    fields: dict[str, object] = {
        "sub": "u42",
        "intent_id": "int-1",
        "max_amount": Decimal("1500.000"),
        "category": "laptops",
        "exp": exp,
        "nonce": "n1",
    }
    return Mandate.model_validate({**fields, **over})


def signed(m: Mandate, key: Ed25519PrivateKey = KEY) -> SignedMandate:
    return SignedMandate(mandate=m, jws=jwt.encode(m.model_dump(mode="json"), key, "EdDSA"))


class FakeKeys:
    async def get(self, refresh: bool = False) -> Ed25519PublicKey:
        return KEY.public_key()
