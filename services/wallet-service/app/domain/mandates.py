"""Mandate claims and their Ed25519 JWS signature (TR-4). Pure: clock and ids passed in."""

import base64
from datetime import datetime, timedelta
from decimal import Decimal

import jwt
from agentbazaar_common.mandate import Mandate, MandateRequest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ALGORITHM = "EdDSA"


class MandateError(ValueError):
    pass


def build_claims(req: MandateRequest, now: datetime, intent_id: str, nonce: str) -> Mandate:
    return Mandate(
        sub=req.user_id,
        intent_id=intent_id,
        max_amount=req.max_amount.quantize(Decimal("0.001")),  # canonical "1500.000"
        category=req.category,
        constraints=req.constraints,
        exp=int((now + timedelta(hours=req.ttl_hours)).timestamp()),
        nonce=nonce,
    )


def load_key(seed_b64: str | None) -> Ed25519PrivateKey:
    """The key is a base64 32-byte Ed25519 seed (env MANDATE_SIGNING_KEY, a secret in k8s).
    No key: a fresh one, so mandates signed before a restart stop verifying (dev only)."""
    if not seed_b64:
        return Ed25519PrivateKey.generate()
    seed = base64.b64decode(seed_b64)
    if len(seed) != 32:
        raise MandateError("MANDATE_SIGNING_KEY must be a base64 32-byte seed")
    return Ed25519PrivateKey.from_private_bytes(seed)


def public_pem(key: Ed25519PrivateKey) -> str:
    raw = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return raw.decode()


def sign(claims: Mandate, key: Ed25519PrivateKey, now: int) -> str:
    """Compact JWS of the claims (camelCase JSON, amounts as strings)."""
    if claims.exp <= now:
        raise MandateError("mandate expired before approval")
    return jwt.encode(claims.model_dump(mode="json"), key, algorithm=ALGORITHM)
