from decimal import Decimal

import pytest
from agentbazaar_common.negotiation import MAX_ROUNDS, MessageType
from app.domain.strategy import Decision, decide
from helpers import mandate, view

T = MessageType


def test_opens_at_75_percent_of_list() -> None:
    assert decide(view(), mandate()) == Decision(T.OFFER, Decimal("1117"))


@pytest.mark.parametrize("rnd", range(1, MAX_ROUNDS + 1))
@pytest.mark.parametrize("max_amount", ["900", "1200", "1500", "5000"])
def test_never_above_mandate_or_list(rnd: int, max_amount: str) -> None:
    v = view(("buyer", T.OFFER, "800"), ("seller", T.COUNTER, "1450"), round=rnd)
    d = decide(v, mandate(max_amount))
    assert d.price is not None
    assert d.price <= Decimal(max_amount) and d.price <= Decimal("1490")


def test_offers_rise_over_rounds() -> None:
    bids = [
        decide(view(("seller", T.COUNTER, "1480"), round=r), mandate()).price for r in (1, 3, 6)
    ]
    assert bids == sorted(bids) and len(set(bids)) == 3


def test_accepts_seller_price_it_would_offer_anyway() -> None:
    v = view(("buyer", T.OFFER, "1117"), ("seller", T.COUNTER, "1100"), round=2)
    assert decide(v, mandate()) == Decision(T.ACCEPT, Decimal("1100"))


def test_final_turn_accepts_within_cap_else_rejects() -> None:
    ok = view(("seller", T.COUNTER, "1400"), round=6, final=True)
    assert decide(ok, mandate()).type is T.ACCEPT
    too_high = view(("seller", T.COUNTER, "1400"), round=6, final=True)
    assert decide(too_high, mandate("1300")) == Decision(T.REJECT, None)
