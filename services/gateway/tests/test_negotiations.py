from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from agentbazaar_common.base import Money
from agentbazaar_common.catalog import ListingOut
from agentbazaar_common.session import SessionStatus, SessionView, StartNegotiation
from app.api.deps import get_catalog
from app.api.negotiations import get_negotiations
from app.config import Settings
from app.domain.tokens import Principal, issue
from app.main import create_app
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

SECRET = "t" * 32


def session(buyer: str = "u42") -> SessionView:
    return SessionView(
        session_id="neg-abc123",
        listing_id="tz-t14",
        listing_title="ThinkPad",
        category="laptops",
        list_price=Money(amount=Decimal("1490")),
        buyer_id=buyer,
        shop_id="techzone",
        status=SessionStatus.BUYER_TURN,
        round=1,
    )


class FakeCatalog:
    async def listing(self, listing_id: str) -> ListingOut:
        return ListingOut(
            id=listing_id,
            shop_id="techzone",
            title="ThinkPad",
            category="laptops",
            specs={},
            price=Money(amount=Decimal("1490")),
            stock=1,
        )


class FakeNegotiations:
    started: list[StartNegotiation] = []

    async def start(self, req: StartNegotiation) -> SessionView:
        self.started.append(req)
        return session(req.mandate.sub)

    async def get(self, session_id: str) -> SessionView | None:
        return session("someone-else") if session_id == "neg-other" else session()


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("DAPR_HTTP_PORT", "3500")  # never contacted
    app = create_app(Settings(jwt_secret=SECRET))
    app.dependency_overrides[get_catalog] = FakeCatalog
    app.dependency_overrides[get_negotiations] = FakeNegotiations
    with TestClient(app) as c:
        yield c


def token(user_id: str = "u42") -> str:
    return issue(Principal(user_id, "Demo"), SECRET, timedelta(minutes=5), datetime.now(UTC))


def auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {token()}"}


def test_start_builds_mandate_for_the_user(client: TestClient) -> None:
    r = client.post(
        "/negotiations", json={"listingId": "tz-t14", "maxAmount": "1500"}, headers=auth()
    )
    assert r.status_code == 201
    m = FakeNegotiations.started[-1].mandate
    assert (m.sub, m.category, m.max_amount) == ("u42", "laptops", Decimal("1500"))


def test_start_needs_auth(client: TestClient) -> None:
    r = client.post("/negotiations", json={"listingId": "tz-t14", "maxAmount": "1500"})
    assert r.status_code == 401


def test_cannot_see_someone_elses_session(client: TestClient) -> None:
    assert client.get("/negotiations/neg-abc123", headers=auth()).status_code == 200
    assert client.get("/negotiations/neg-other", headers=auth()).status_code == 404


def test_subscription_lists_live_topics(client: TestClient) -> None:
    topics = {s["topic"] for s in client.get("/dapr/subscribe").json()}
    assert {"negotiation.message", "guardrail.violation"} <= topics


def test_events_reach_only_the_owner(client: TestClient) -> None:
    with client.websocket_connect(f"/live?token={token()}") as ws:
        event = {
            "data": {
                "sessionId": "neg-abc123",
                "buyerId": "u42",
                "party": "seller",
                "violations": [],
                "text": "x",
            }
        }
        other = {"data": {"session": session("u99").model_dump(mode="json")}}
        assert client.post("/events/negotiation.started", json=other).json()["status"] == "SUCCESS"
        client.post("/events/guardrail.violation", json=event)
        got = ws.receive_json()
        assert got["topic"] == "guardrail.violation" and got["data"]["buyerId"] == "u42"


def test_live_rejects_bad_token(client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/live?token=bad") as ws:
        ws.receive_json()
