from decimal import Decimal

import pytest
from agentbazaar_common.base import Money
from agentbazaar_common.negotiation import MessageType, NegotiationMessage
from pydantic import ValidationError


def msg(**kw: object) -> NegotiationMessage:
    base: dict[str, object] = {"sessionId": "neg-1", "round": 1, "from": "buyer:u42"}
    return NegotiationMessage.model_validate(base | kw)


def test_offer_parses_camel_case_and_from_alias() -> None:
    m = msg(type="OFFER", price={"amount": "1300.00", "currency": "TND"})
    assert m.sender == "buyer:u42"
    assert m.price == Money(amount=Decimal("1300.00"))
    dumped = m.model_dump(mode="json")
    assert dumped["from"] == "buyer:u42" and dumped["sessionId"] == "neg-1"
    assert dumped["price"]["amount"] == "1300.00"


@pytest.mark.parametrize("t", ["OFFER", "COUNTER", "ACCEPT"])
def test_priced_types_require_price(t: str) -> None:
    with pytest.raises(ValidationError):
        msg(type=t)


def test_reject_needs_no_price() -> None:
    assert msg(type="REJECT").type is MessageType.REJECT


def test_round_above_max_is_rejected() -> None:
    with pytest.raises(ValidationError):
        msg(type="REJECT", round=7)


@pytest.mark.parametrize("amount", ["-1", "1.0001"])
def test_money_rejects_negative_and_sub_millime_amounts(amount: str) -> None:
    with pytest.raises(ValidationError):
        Money(amount=Decimal(amount))


def test_money_rejects_other_currency() -> None:
    with pytest.raises(ValidationError):
        Money.model_validate({"amount": "1", "currency": "EUR"})
