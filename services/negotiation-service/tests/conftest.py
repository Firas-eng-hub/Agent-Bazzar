from decimal import Decimal

import pytest
from agentbazaar_common.base import Money
from agentbazaar_common.mandate import Mandate, SignedMandate
from agentbazaar_common.session import OpenSession
from app.domain.state import SessionState

NOW = 1_800_000_000.0


def open_req(session_id: str = "neg-test1") -> OpenSession:
    return OpenSession(
        session_id=session_id,
        listing_id="tz-t14",
        listing_title="ThinkPad T14",
        category="laptops",
        list_price=Money(amount=Decimal("1490")),
        buyer_id="u42",
        buyer_app_id="buyer-agent",
        shop_id="techzone",
        seller_app_id="seller-techzone",
        mandate=SignedMandate(
            jws="header.payload.sig",  # the guardrail (faked here) verifies it
            mandate=Mandate(
                sub="u42",
                intent_id="int-1",
                max_amount=Decimal("1500"),
                category="laptops",
                exp=int(NOW) + 86400,
                nonce="n1",
            ),
        ),
        intent_id="int-1",
    )


@pytest.fixture
def session() -> SessionState:
    return SessionState.opened(open_req(), NOW)
