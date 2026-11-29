from decimal import Decimal

from agentbazaar_common.base import Money
from agentbazaar_common.negotiation import MAX_ROUNDS, MessageType
from agentbazaar_common.session import AgentMove, Party, SessionStatus
from app.domain import protocol
from app.domain.state import SessionState
from conftest import NOW

T = MessageType


def move(t: MessageType, price: str | None = None) -> AgentMove:
    return AgentMove(type=t, price=Money(amount=Decimal(price)) if price else None)


def play(s: SessionState, party: Party, t: MessageType, price: str | None = None) -> SessionState:
    msg = protocol.to_message(s, party, move(t, price))
    assert protocol.protocol_error(s, party, msg) is None
    return protocol.apply(s, party, msg, NOW)


def error(s: SessionState, party: Party, t: MessageType, price: str | None = None) -> str | None:
    return protocol.protocol_error(s, party, protocol.to_message(s, party, move(t, price)))


def test_buyer_opens_then_seller_counters(session: SessionState) -> None:
    s = play(session, Party.BUYER, T.OFFER, "1100")
    assert (s.status, s.round) == (SessionStatus.SELLER_TURN, 1)
    s = play(s, Party.SELLER, T.COUNTER, "1400")
    assert (s.status, s.round) == (SessionStatus.BUYER_TURN, 2)
    assert [m.sender for m in s.messages] == ["buyer:u42", "seller:techzone"]


def test_wrong_turn_and_wrong_type_are_errors(session: SessionState) -> None:
    assert error(session, Party.SELLER, T.COUNTER, "1400") == "not the seller's turn"
    s = play(session, Party.BUYER, T.OFFER, "1100")
    assert error(s, Party.SELLER, T.OFFER, "1400") == "seller may not send OFFER"


def test_accept_must_repeat_last_price(session: SessionState) -> None:
    assert error(session, Party.BUYER, T.ACCEPT, "1490") == "nothing to accept"
    s = play(session, Party.BUYER, T.OFFER, "1100")
    s = play(s, Party.SELLER, T.COUNTER, "1400")
    assert error(s, Party.BUYER, T.ACCEPT, "1300") is not None
    s = play(s, Party.BUYER, T.ACCEPT, "1400.000")
    assert s.status is SessionStatus.AGREED
    assert s.agreed_price == Money(amount=Decimal("1400"))


def test_seller_can_accept_buyer_offer(session: SessionState) -> None:
    s = play(session, Party.BUYER, T.OFFER, "1350")
    s = play(s, Party.SELLER, T.ACCEPT, "1350")
    assert s.status is SessionStatus.AGREED


def test_reject_fails_the_session(session: SessionState) -> None:
    s = play(session, Party.BUYER, T.OFFER, "1000")
    s = play(s, Party.SELLER, T.REJECT)
    assert (s.status, s.reason) == (SessionStatus.FAILED, "rejected by seller")


def test_after_six_rounds_buyer_may_only_close(session: SessionState) -> None:
    s = session
    for _ in range(MAX_ROUNDS):
        s = play(s, Party.BUYER, T.OFFER, "1000")
        s = play(s, Party.SELLER, T.COUNTER, "1400")
    assert (s.round, s.final_turn, s.status) == (MAX_ROUNDS, True, SessionStatus.BUYER_TURN)
    assert error(s, Party.BUYER, T.OFFER, "1100") == "last round: only ACCEPT or REJECT"
    assert play(s, Party.BUYER, T.REJECT).status is SessionStatus.FAILED


def test_timeout(session: SessionState) -> None:
    assert not protocol.timed_out(session, NOW + 30, 30)
    assert protocol.timed_out(session, NOW + 30.1, 30)


def test_view_hides_mandate(session: SessionState) -> None:
    dumped = session.view().model_dump(mode="json")
    assert "mandate" not in dumped and "buyerAppId" not in dumped
