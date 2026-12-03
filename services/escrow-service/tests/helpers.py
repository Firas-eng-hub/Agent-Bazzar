from decimal import Decimal

from agentbazaar_common.base import Money
from agentbazaar_common.escrow import StartEscrow
from agentbazaar_common.intent import Deal
from agentbazaar_common.mandate import Mandate, SignedMandate


def start(sub: str = "u42") -> StartEscrow:
    m = Mandate(
        sub=sub,
        intent_id="int-1",
        max_amount=Decimal("1500"),
        category="laptops",
        exp=4_000_000_000,
        nonce="n1",
    )
    deal = Deal(
        session_id="neg-1-techzone",
        listing_id="tz-lat",
        listing_title="Latitude",
        shop_id="techzone",
        price=Money(amount=Decimal("1340")),
        delivery_days=3,
        shop_rating=4.2,
    )
    return StartEscrow(
        intent_id="int-1", buyer_id="u42", deal=deal, signed=SignedMandate(mandate=m, jws="a.b.c")
    )
