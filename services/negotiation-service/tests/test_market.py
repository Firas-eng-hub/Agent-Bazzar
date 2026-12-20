from decimal import Decimal as D

import pytest
from agentbazaar_common.market import MarketStatus, OpenMarket
from agentbazaar_common.session import Party
from app.domain import market
from app.domain.market import MarketState, Refusal

NOW, VALIDITY = 1_800_000_000.0, 30.0
TZ, MD = "neg-1-techzone", "neg-1-medina"


@pytest.fixture
def m() -> MarketState:
    """TechZone asks 1150, Medina 1100, both valid until NOW + 30."""
    s = market.opened(
        OpenMarket(market_id="int-1", buyer_id="u42", sessions={TZ: "techzone", MD: "medina"})
    )
    return offer(offer(s, TZ, "1150"), MD, "1100")


def offer(s: MarketState, sid: str, price: str, rnd: int = 1, now: float = NOW) -> MarketState:
    nxt, refusal = market.submit(s, sid, D(price), rnd, now, VALIDITY)
    assert refusal is None
    return nxt


def test_best_offer_and_the_view_of_each_shop(m: MarketState) -> None:
    best = market.best(m, NOW)
    other = market.best(m, NOW, excluding=MD)
    assert best is not None and (best.shop_id, best.price) == ("medina", D("1100"))
    assert other is not None and other.shop_id == "techzone"


def test_an_offer_expires_exactly_at_its_deadline(m: MarketState) -> None:
    assert market.best(m, NOW + 29.9) is not None
    assert market.best(m, NOW + 30) is None  # even if no reminder has fired yet
    _, refusal = market.claim(m, MD, D("1100"), Party.BUYER, NOW + 30)
    assert refusal is Refusal.EXPIRED


def test_a_retried_offer_does_not_restart_the_deadline(m: MarketState) -> None:
    again = offer(m, MD, "1100", rnd=1, now=NOW + 20)
    assert again.offers[MD].expires_at == NOW + 30


def test_a_new_round_renews_the_offer(m: MarketState) -> None:
    assert offer(m, MD, "1090", rnd=2, now=NOW + 20).offers[MD].expires_at == NOW + 50


def test_a_firm_offer_cannot_be_raised_before_it_expires(m: MarketState) -> None:
    s, refusal = market.submit(m, MD, D("1120"), 2, NOW + 10, VALIDITY)
    assert (s, refusal) == (m, Refusal.RAISED)
    assert offer(m, MD, "1120", rnd=2, now=NOW + 30).offers[MD].price == D("1120")


def test_late_and_conflicting_offers_are_refused(m: MarketState) -> None:
    m = offer(m, MD, "1090", rnd=2)
    assert market.submit(m, MD, D("1080"), 1, NOW, VALIDITY)[1] is Refusal.OLD
    assert market.submit(m, MD, D("1080"), 2, NOW, VALIDITY)[1] is Refusal.PRICE


def test_two_claims_one_winner(m: MarketState) -> None:
    s, first = market.claim(m, TZ, D("1150"), Party.BUYER, NOW)
    s, second = market.claim(s, MD, D("1100"), Party.BUYER, NOW)
    assert (first, second) == (None, Refusal.CLOSED)
    assert s.status is MarketStatus.WON
    assert s.win is not None and s.win.session_id == TZ


def test_a_repeated_claim_gets_the_same_answer_even_after_the_deadline(m: MarketState) -> None:
    s, _ = market.claim(m, MD, D("1100"), Party.BUYER, NOW)
    assert market.claim(s, MD, D("1100"), Party.BUYER, NOW + 60) == (s, None)


def test_the_buyer_must_claim_the_price_of_the_firm_offer(m: MarketState) -> None:
    assert market.claim(m, MD, D("1000"), Party.BUYER, NOW)[1] is Refusal.PRICE


def test_a_shop_may_win_by_accepting_the_buyers_bid(m: MarketState) -> None:
    s, refusal = market.claim(m, TZ, D("1090"), Party.SELLER, NOW)
    assert refusal is None and s.win is not None and s.win.price == D("1090")


def test_unknown_and_ended_negotiations_cannot_act(m: MarketState) -> None:
    assert market.claim(m, "neg-x", D("1"), Party.SELLER, NOW)[1] is Refusal.UNKNOWN
    left = market.leave(m, MD)
    assert market.claim(left, MD, D("1100"), Party.BUYER, NOW)[1] is Refusal.LEFT


def test_no_deal_when_everyone_has_left(m: MarketState) -> None:
    s = market.leave(m, MD)
    assert s.status is MarketStatus.OPEN and market.best(s, NOW, excluding=TZ) is None
    s = market.leave(market.leave(s, TZ), TZ)
    assert s.status is MarketStatus.NO_DEAL


def test_expire_drops_only_old_offers(m: MarketState) -> None:
    m = offer(m, MD, "1090", rnd=2, now=NOW + 20)
    assert market.expire(m, NOW + 10) is m
    assert list(market.expire(m, NOW + 30).offers) == [MD]


def test_state_survives_a_json_round_trip(m: MarketState) -> None:
    """The actor saves JSON: prices and deadlines must come back identical."""
    assert MarketState.model_validate(m.model_dump(mode="json")) == m
