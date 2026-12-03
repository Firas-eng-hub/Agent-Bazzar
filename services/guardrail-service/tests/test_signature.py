from agentbazaar_common.mandate import SignedMandate
from app.domain.signature import signature_error
from mandates import KEY, OTHER_KEY, mandate, signed

EXP = 4_000_000_000


def test_valid_signature() -> None:
    assert signature_error(signed(mandate(EXP)), KEY.public_key()) is None


def test_signature_from_another_key_is_rejected() -> None:
    err = signature_error(signed(mandate(EXP), OTHER_KEY), KEY.public_key())
    assert err == "the mandate signature is invalid"


def test_claims_raised_after_signing_are_rejected() -> None:
    s = signed(mandate(EXP))
    tampered = SignedMandate(mandate=mandate(EXP, max_amount="5000"), jws=s.jws)
    assert signature_error(tampered, KEY.public_key()) == "the mandate was changed after signing"


def test_garbage_token_is_rejected() -> None:
    s = SignedMandate(mandate=mandate(EXP), jws="not.a.jws")
    assert signature_error(s, KEY.public_key()) == "the mandate signature is invalid"
