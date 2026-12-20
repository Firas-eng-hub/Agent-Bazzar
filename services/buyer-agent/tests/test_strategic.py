from decimal import Decimal as D

import pytest
from agentbazaar_common.negotiation import MAX_ROUNDS, MessageType
from agentbazaar_common.session import SessionView
from app.domain.strategic import decide, estimate_floor, target
from app.domain.strategy import Decision
from helpers import LIST, mandate, view

T = MessageType


def asks(*prices: str) -> SessionView:
    """A session where the shop asked these prices, one per round."""
    v = view(*[("seller", T.COUNTER, p) for p in prices], round=len(prices) + 1)
    for i, m in enumerate(v.messages):
        m.round = i + 1
    return v


def test_target_is_the_nash_split_of_the_design_example() -> None:
    assert target(D("1150"), D("1000")) == D("1075")


def test_target_never_exceeds_the_alternative() -> None:
    assert target(D("1000"), D("1200")) == D("1000")


def test_floor_estimate_without_any_ask_is_the_prior_mean() -> None:
    assert estimate_floor(view()) == LIST * D("0.85")


def test_floor_estimate_is_lower_for_a_shop_that_concedes_fast() -> None:
    assert estimate_floor(asks("1350", "1250")) < estimate_floor(asks("1480", "1470"))


@pytest.mark.parametrize("price", ["1490", "1300", "1043", "500"])
def test_floor_estimate_is_never_above_the_lowest_ask(price: str) -> None:
    assert estimate_floor(asks(price)) <= D(price)


@pytest.mark.parametrize("rnd", range(1, MAX_ROUNDS + 1))
@pytest.mark.parametrize("max_amount", ["900", "1200", "1500", "5000"])
@pytest.mark.parametrize("alternative", [None, "850", "1300"])
def test_never_above_mandate_list_or_alternative(
    rnd: int, max_amount: str, alternative: str | None
) -> None:
    v = view(("buyer", T.OFFER, "800"), ("seller", T.COUNTER, "1450"), round=rnd)
    d = decide(v, mandate(max_amount), D(alternative) if alternative else None)
    assert d.price is not None
    assert d.price <= min(D(max_amount), LIST, D(alternative or "9999"))


def test_a_better_alternative_lowers_the_bid() -> None:
    v = view(("seller", T.COUNTER, "1450"), round=4)
    alone, competing = decide(v, mandate()), decide(v, mandate(), D("1200"))
    assert alone.price is not None and competing.price is not None
    assert competing.price < alone.price


def test_leaves_when_another_shop_asks_less_than_our_own_bid() -> None:
    v = view(("buyer", T.OFFER, "1200"), ("seller", T.COUNTER, "1400"), round=3)
    assert decide(v, mandate(), D("1150")) == Decision(T.REJECT, None)


def test_accepts_when_the_shop_stopped_conceding() -> None:
    assert decide(asks("1300", "1300"), mandate()) == Decision(T.ACCEPT, D("1300"))


def test_waits_when_the_next_concession_is_worth_it() -> None:
    assert decide(asks("1450", "1380"), mandate()).type is T.OFFER


def test_final_turn_accepts_only_the_best_price() -> None:
    v = view(("seller", T.COUNTER, "1300"), round=6, final=True)
    assert decide(v, mandate(), D("1350")) == Decision(T.ACCEPT, D("1300"))
    assert decide(v, mandate(), D("1250")) == Decision(T.REJECT, None)
