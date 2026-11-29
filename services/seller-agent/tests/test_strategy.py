from decimal import Decimal

import pytest
from agentbazaar_common.negotiation import MAX_ROUNDS, MessageType
from app.domain.strategy import CONCESSIONS, Decision, FloorBreach, decide, guard
from helpers import FLOOR, LIST, view

T = MessageType


@pytest.mark.parametrize("style", list(CONCESSIONS))
@pytest.mark.parametrize("offer", ["1", "600", "1249.999", "1250", "1300", "1490", "9999"])
@pytest.mark.parametrize("rnd", range(1, MAX_ROUNDS + 1))
def test_never_below_floor(style: str, offer: str, rnd: int) -> None:
    d = decide(view(("buyer", T.OFFER, offer), round=rnd), LIST, FLOOR, style)
    assert d.price is not None and d.price >= FLOOR


def test_accepts_offer_that_reaches_ask() -> None:
    d = decide(view(("buyer", T.OFFER, "1450")), LIST, FLOOR, "aggressive")
    assert d == Decision(T.ACCEPT, Decimal("1450"))


def test_counters_lowball() -> None:
    d = decide(view(("buyer", T.OFFER, "900")), LIST, FLOOR, "aggressive")
    assert d.type is T.COUNTER and Decimal("1250") <= d.price <= LIST  # type: ignore[operator]


def test_styles_concede_differently_in_round_one() -> None:
    v = view(("buyer", T.OFFER, "900"))
    asks = {s: decide(v, LIST, FLOOR, s).price for s in CONCESSIONS}
    assert asks["aggressive"] < asks["haggler"] < asks["firm"]  # type: ignore[operator]


def test_never_raises_own_ask() -> None:
    v = view(("buyer", T.OFFER, "900"), ("seller", T.COUNTER, "1300"), ("buyer", T.OFFER, "950"))
    assert decide(v, LIST, FLOOR, "firm").price == Decimal("1300")


def test_question_gets_a_counter() -> None:
    v = view(("buyer", T.QUESTION, None))
    assert decide(v, LIST, FLOOR, "haggler").type is T.COUNTER


def test_guard_rejects_below_floor() -> None:
    with pytest.raises(FloorBreach):
        guard(Decision(T.ACCEPT, Decimal("1249")), FLOOR)
