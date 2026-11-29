from datetime import UTC, datetime, timedelta

import pytest
from app.domain.tokens import InvalidToken, Principal, issue, verify

SECRET = "s" * 32


def test_roundtrip() -> None:
    token = issue(Principal("u42", "Demo"), SECRET, timedelta(minutes=5), datetime.now(UTC))
    assert verify(token, SECRET) == Principal("u42", "Demo")


def test_expired_token_is_rejected() -> None:
    past = datetime.now(UTC) - timedelta(hours=2)
    token = issue(Principal("u42", "Demo"), SECRET, timedelta(minutes=5), past)
    with pytest.raises(InvalidToken):
        verify(token, SECRET)


def test_wrong_secret_is_rejected() -> None:
    token = issue(Principal("u42", "Demo"), SECRET, timedelta(minutes=5), datetime.now(UTC))
    with pytest.raises(InvalidToken):
        verify(token, "x" * 32)
