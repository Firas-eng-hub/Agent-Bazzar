from decimal import Decimal

from agentbazaar_common.base import Money
from agentbazaar_common.mandate import Mandate
from agentbazaar_common.negotiation import MessageType, NegotiationMessage
from agentbazaar_common.session import SessionStatus, SessionView

LIST = Decimal("1490")


def mandate(max_amount: str = "1500") -> Mandate:
    return Mandate(
        sub="u42",
        intent_id="int-1",
        max_amount=Decimal(max_amount),
        category="laptops",
        exp=4_000_000_000,
        nonce="n1",
    )


def view(
    *moves: tuple[str, MessageType, str | None], round: int = 1, final: bool = False
) -> SessionView:
    msgs = [
        NegotiationMessage(
            session_id="neg-test1",
            round=round,
            sender=f"{who}:x",
            type=t,
            price=Money(amount=Decimal(p)) if p else None,
            text="hi",
        )
        for who, t, p in moves
    ]
    return SessionView(
        session_id="neg-test1",
        listing_id="tz-t14",
        listing_title="ThinkPad T14",
        category="laptops",
        list_price=Money(amount=LIST),
        buyer_id="u42",
        shop_id="techzone",
        status=SessionStatus.BUYER_TURN,
        round=round,
        final_turn=final,
        messages=msgs,
    )
