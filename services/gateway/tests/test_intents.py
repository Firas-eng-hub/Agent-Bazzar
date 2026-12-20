from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from agentbazaar_common.base import Money
from agentbazaar_common.escrow import EscrowView
from agentbazaar_common.intent import IntentStart, IntentView
from agentbazaar_common.mandate import Mandate, MandateOut, MandateRequest, MandateStatus
from agentbazaar_common.session import SessionStatus, SessionView
from app.api.deps import get_wallet
from app.api.intents import get_agents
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


def claims(user_id: str = "u42") -> Mandate:
    return Mandate(
        sub=user_id,
        intent_id="int-1",
        max_amount=Decimal("1500.000"),
        category="laptops",
        exp=4_000_000_000,
        nonce="n1",
    )


class FakeWallet:
    issued: list[MandateRequest] = []

    async def issue_mandate(self, req: MandateRequest) -> MandateOut:
        self.issued.append(req)
        return MandateOut(mandate=claims(req.user_id), status=MandateStatus.DRAFT)

    async def approve_mandate(self, intent_id: str, user_id: str) -> MandateOut:
        return MandateOut(mandate=claims(user_id), status=MandateStatus.APPROVED, jws="a.b.c")


class FakeAgents:
    started: list[IntentStart] = []

    async def start_intent(self, start: IntentStart) -> None:
        self.started.append(start)

    async def intent(self, intent_id: str) -> IntentView | None:
        return None

    async def session(self, session_id: str) -> SessionView | None:
        return session("someone-else") if session_id == "neg-other" else session()

    async def escrow_view(self, escrow_id: str) -> EscrowView | None:
        return None


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("DAPR_HTTP_PORT", "3500")  # never contacted
    app = create_app(Settings(jwt_secret=SECRET))
    app.dependency_overrides[get_wallet] = FakeWallet
    app.dependency_overrides[get_agents] = FakeAgents
    with TestClient(app) as c:
        yield c


def token(user_id: str = "u42") -> str:
    return issue(Principal(user_id, "Demo"), SECRET, timedelta(minutes=5), datetime.now(UTC))


def auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {token()}"}


def test_intent_drafts_a_mandate_for_the_user(client: TestClient) -> None:
    body = {"category": "laptops", "maxAmount": "1500", "minRamGb": 16}
    r = client.post("/intents", json=body, headers=auth())
    assert r.status_code == 201 and r.json()["status"] == "DRAFT"
    req = FakeWallet.issued[-1]
    assert (req.user_id, req.max_amount, req.constraints.min_ram_gb) == ("u42", 1500, 16)
    assert FakeAgents.started == []  # nothing starts before approval (BR-2)


def test_approve_publishes_the_signed_intent(client: TestClient) -> None:
    r = client.post("/intents/int-1/approve", headers=auth())
    assert r.status_code == 202 and r.json()["status"] == "STARTING"
    start = FakeAgents.started[-1]
    assert (start.intent_id, start.buyer_id, start.signed.jws) == ("int-1", "u42", "a.b.c")


def test_approve_takes_the_negotiation_mode(client: TestClient) -> None:
    client.post("/intents/int-1/approve", headers=auth())
    assert FakeAgents.started[-1].mode == "standard"  # no body: the default
    r = client.post("/intents/int-1/approve", headers=auth(), json={"mode": "strategic"})
    assert r.json()["mode"] == "strategic" and FakeAgents.started[-1].mode == "strategic"
    bad = client.post("/intents/int-1/approve", headers=auth(), json={"mode": "game"})
    assert bad.status_code == 422


def test_intents_need_auth(client: TestClient) -> None:
    assert (
        client.post("/intents", json={"category": "laptops", "maxAmount": "1"}).status_code == 401
    )
    assert client.post("/intents/int-1/approve").status_code == 401


def test_unknown_intent_and_escrow_are_404(client: TestClient) -> None:
    assert client.get("/intents/int-x", headers=auth()).status_code == 404
    assert client.get("/escrows/esc-x", headers=auth()).status_code == 404


def test_cannot_see_someone_elses_session(client: TestClient) -> None:
    assert client.get("/negotiations/neg-abc123", headers=auth()).status_code == 200
    assert client.get("/negotiations/neg-other", headers=auth()).status_code == 404


def test_subscription_lists_live_topics(client: TestClient) -> None:
    topics = {s["topic"] for s in client.get("/dapr/subscribe").json()}
    assert {
        "negotiation.message",
        "guardrail.violation",
        "intent.updated",
        "market.best_offer_changed",
        "market.offer_changed",
        "market.closed",
        "escrow.completed",
    } <= topics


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


def test_event_owner_reads_nested_views() -> None:
    from app.domain.events import event_owner

    assert event_owner({"buyerId": "u1"}) == "u1"
    assert event_owner({"intent": {"buyerId": "u2"}}) == "u2"
    assert event_owner({"escrow": {"buyerId": "u3"}}) == "u3"
    assert event_owner({"nothing": 1}) is None
