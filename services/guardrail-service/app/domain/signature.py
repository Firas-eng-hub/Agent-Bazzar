"""Mandate signature check (TR-4). Pure: the public key is passed in."""

import jwt
from agentbazaar_common.mandate import Mandate, SignedMandate
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from pydantic import ValidationError


def load_public_key(pem: str) -> Ed25519PublicKey:
    key = load_pem_public_key(pem.encode())
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("mandate key is not Ed25519")
    return key


def signature_error(signed: SignedMandate, key: Ed25519PublicKey) -> str | None:
    """None when the JWS is valid and its payload is exactly the claims we were given.
    Expiry is not checked here: the rules report it as its own violation."""
    try:
        payload = jwt.decode(signed.jws, key, algorithms=["EdDSA"], options={"verify_exp": False})
    except jwt.PyJWTError:
        return "the mandate signature is invalid"
    try:
        signed_claims = Mandate.model_validate(payload)
    except ValidationError:
        return "the signed mandate is malformed"
    if signed_claims != signed.mandate:
        return "the mandate was changed after signing"
    return None
