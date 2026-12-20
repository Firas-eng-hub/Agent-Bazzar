from decimal import Decimal as D

import pytest
from agentbazaar_common.negotiation import MAX_ROUNDS, MessageType
from app.domain import strategy
from app.domain.strategic import decide
from app.domain.strategy import CONCESSIONS, Decision
from helpers import FLOOR, LIST, view

T = MessageType


@pytest.mark.parametrize("style", list(CONCESSIONS))
@pytest.mark.parametrize("rival", ["1", "1249", "1250", "1264", "1265", "1400", "9999"])
@pytest.mark.parametrize("rnd", range(1, MAX_ROUNDS + 1))
def test_never_below_floor(style: str, rival: str, rnd: int) -> None:
    d = decide(view(("buyer", T.OFFER, "900"), round=rnd), LIST, FLOOR, style, D(rival))
    assert d.price is not None and d.price >= FLOOR


@pytest.mark.parametrize("style", list(CONCESSIONS))
def test_same_as_standard_without_a_rival(style: str) -> None:
    v = view(("buyer", T.OFFER, "900"), round=3)
    assert decide(v, LIST, FLOOR, style) == strategy.decide(v, LIST, FLOOR, style)


def test_undercuts_a_rival_by_one_percent_of_list() -> None:
    d = decide(view(("buyer", T.OFFER, "900")), LIST, FLOOR, "firm", D("1400"))
    assert d == Decision(T.COUNTER, D("1386"))  # 1400 - 14.9, rounded up


def test_ignores_a_rival_that_is_more_expensive() -> None:
    d = decide(view(("buyer", T.OFFER, "900")), LIST, FLOOR, "firm", D("1489"))
    assert d == Decision(T.COUNTER, D("1478"))


def test_holds_its_price_when_it_cannot_beat_the_rival() -> None:
    d = decide(view(("buyer", T.OFFER, "900")), LIST, FLOOR, "firm", D("1200"))
    assert d == Decision(T.COUNTER, D("1478"))


def test_never_raises_its_own_ask() -> None:
    v = view(("buyer", T.OFFER, "900"), ("seller", T.COUNTER, "1300"), ("buyer", T.OFFER, "950"))
    assert decide(v, LIST, FLOOR, "firm", D("1480")).price == D("1300")
