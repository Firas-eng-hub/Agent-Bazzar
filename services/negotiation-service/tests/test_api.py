from collections.abc import Iterator
from decimal import Decimal

import pytest
from agentbazaar_common.base import Money
from agentbazaar_common.session import SessionStatus, SessionView
from app.api.routes import get_views
from app.main import create_app
from fastapi.testclient import TestClient


class FakeViews:
    async def get(self, session_id: str) -> SessionView | None:
        if session_id != "neg-known":
            return None
        return SessionView(
            session_id=session_id,
            listing_id="tz-t14",
            listing_title="T14",
            category="laptops",
            list_price=Money(amount=Decimal("1490")),
            buyer_id="u42",
            shop_id="techzone",
            status=SessionStatus.SELLER_TURN,
            round=2,
        )


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("DAPR_HTTP_PORT", "3500")
    app = create_app()
    app.dependency_overrides[get_views] = FakeViews
    yield TestClient(app)  # no lifespan: actor registration needs a sidecar


def test_get_reads_the_read_model(client: TestClient) -> None:
    r = client.get("/sessions/neg-known")
    assert r.status_code == 200 and r.json()["status"] == "SELLER_TURN"
    assert client.get("/sessions/neg-unknown").status_code == 404
