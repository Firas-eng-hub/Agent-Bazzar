from decimal import Decimal

from agentbazaar_common.base import Money
from agentbazaar_common.negotiation import MessageType, NegotiationMessage
from agentbazaar_common.session import SessionStatus, SessionView

LIST, FLOOR = Decimal("1490"), Decimal("1250")


def view(*moves: tuple[str, MessageType, str | None], round: int = 1) -> SessionView:
    """moves: (sender prefix 'buyer'|'seller', type, price)."""
    msgs = [
        NegotiationMessage(
            session_id="neg-test1",
            round=max(1, round),
            sender=f"{who}:{'u42' if who == 'buyer' else 'techzone'}",
            type=t,
            price=Money(amount=Decimal(p)) if p else None,
            text="hello",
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
        status=SessionStatus.SELLER_TURN,
        round=round,
        messages=msgs,
    )
