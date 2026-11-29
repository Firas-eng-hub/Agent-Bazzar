from app.domain.passwords import hash_password, verify_password


def test_roundtrip() -> None:
    stored = hash_password("s3cret")
    assert verify_password("s3cret", stored)
    assert not verify_password("wrong", stored)


def test_salt_makes_hashes_differ() -> None:
    assert hash_password("x") != hash_password("x")


def test_malformed_hash_is_rejected() -> None:
    assert not verify_password("x", "garbage")
    assert not verify_password("x", "md5$aa$bb")
