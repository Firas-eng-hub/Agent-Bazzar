"""Protocol rules (BR-7, BR-8, BR-11). Pure: state in, new state out.

A round is one buyer move plus the seller's reply. After the seller's reply in the
last round, the buyer gets one closing move that may only be ACCEPT or REJECT.
"""

from agentbazaar_common.negotiation import MAX_ROUNDS, MessageType, NegotiationMessage
from agentbazaar_common.session import AgentMove, Party, SessionStatus

from app.domain.state import SessionState

T = MessageType
ALLOWED = {
    Party.BUYER: {T.OFFER, T.COUNTER, T.QUESTION, T.ACCEPT, T.REJECT},
    Party.SELLER: {T.COUNTER, T.QUESTION, T.ACCEPT, T.REJECT},
}
CLOSING = {T.ACCEPT, T.REJECT}


def to_message(s: SessionState, party: Party, move: AgentMove) -> NegotiationMessage:
    """The service, not the agent, sets session, round and sender."""
    return NegotiationMessage(
        session_id=s.session_id,
        round=s.round,
        sender=s.sender(party),
        type=move.type,
        price=move.price,
        terms=move.terms,
        text=move.text,
    )


def last_price_from(s: SessionState, party: Party) -> NegotiationMessage | None:
    prefix = s.sender(party)
    for m in reversed(s.messages):
        if m.sender == prefix and m.price is not None:
            return m
    return None


def protocol_error(s: SessionState, party: Party, msg: NegotiationMessage) -> str | None:
    if s.turn is not party:
        return f"not the {party}'s turn"
    if msg.type not in ALLOWED[party]:
        return f"{party} may not send {msg.type}"
    if s.final_turn and msg.type not in CLOSING:
        return "last round: only ACCEPT or REJECT"
    if msg.type is T.ACCEPT:
        other = last_price_from(s, Party.SELLER if party is Party.BUYER else Party.BUYER)
        if other is None or other.price is None:
            return "nothing to accept"
        if msg.price != other.price:
            return "ACCEPT must repeat the other party's last price"
    return None


def apply(s: SessionState, party: Party, msg: NegotiationMessage, now: float) -> SessionState:
    """Record an accepted (valid, guardrail-approved) message and move the session on."""
    nxt = s.model_copy(deep=True)
    nxt.messages.append(msg)
    nxt.turn_started_at = now
    if msg.type is T.ACCEPT:
        nxt.status, nxt.agreed_price = SessionStatus.AGREED, msg.price
    elif msg.type is T.REJECT:
        nxt.status, nxt.reason = SessionStatus.FAILED, f"rejected by {party}"
    elif party is Party.BUYER:
        nxt.status = SessionStatus.SELLER_TURN
    else:
        nxt.status = SessionStatus.BUYER_TURN
        if nxt.round >= MAX_ROUNDS:
            nxt.final_turn = True
        else:
            nxt.round += 1
    return nxt


def end(s: SessionState, status: SessionStatus, reason: str, now: float) -> SessionState:
    nxt = s.model_copy(deep=True)
    nxt.status, nxt.reason, nxt.turn_started_at = status, reason, now
    return nxt


def timed_out(s: SessionState, now: float, timeout: float) -> bool:
    return not s.terminal and now - s.turn_started_at > timeout
