from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from agentbazaar_common.base import Money
from agentbazaar_common.intent import IntentStart
from agentbazaar_common.llm import LLMError
from agentbazaar_common.mandate import SignedMandate
from agentbazaar_common.negotiation import MessageType
from agentbazaar_common.session import SessionStatus
from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient
from helpers import mandate, view


class FakeWorkflows:
    def __init__(self) -> None:
        self.started: dict[str, dict[str, Any]] = {}
        self.events: list[tuple[str, str]] = []

    async def exists(self, instance_id: str) -> bool:
        return instance_id in self.started

    async def start(self, instance_id: str, data: dict[str, Any]) -> None:
        self.started[instance_id] = data

    async def raise_event(self, instance_id: str, name: str, data: dict[str, Any]) -> None:
        self.events.append((instance_id, name))


FAKE_WF = FakeWorkflows()


class DownTalker:
    async def say(self, task: str, instance_id: str) -> str:
        raise LLMError("down")


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("DAPR_HTTP_PORT", "3500")  # never contacted
    app = create_app(Settings(), talker=DownTalker(), workflows=FAKE_WF)
    with TestClient(app) as c:
        yield c


def test_turn_with_llm_down_uses_template(client: TestClient) -> None:
    body = {"session": view().model_dump(mode="json"), "mandate": mandate().model_dump(mode="json")}
    r = client.post("/turn", json=body)
    assert r.status_code == 200
    assert r.json()["type"] == "OFFER" and "1117" in r.json()["text"]


def test_turn_without_mandate_is_refused(client: TestClient) -> None:
    assert client.post("/turn", json={"session": view().model_dump(mode="json")}).status_code == 422


def _start(sub: str = "u42") -> dict[str, object]:
    signed = SignedMandate(mandate=mandate(), jws="a.b.c")
    data = IntentStart(intent_id="int-1", buyer_id=sub, signed=signed).model_dump(mode="json")
    return {"data": data}


def test_subscribes_to_intents_and_negotiation_results(client: TestClient) -> None:
    topics = {s["topic"] for s in client.get("/dapr/subscribe").json()}
    assert topics == {"intent.created", "negotiation.agreed", "negotiation.failed"}


def test_intent_created_starts_one_workflow(client: TestClient) -> None:
    FAKE_WF.started.clear()
    for _ in range(2):  # redelivery
        r = client.post("/events/intent-created", json=_start())
        assert r.json() == {"status": "SUCCESS"}
    assert list(FAKE_WF.started) == ["int-1"]


def test_intent_for_someone_elses_mandate_is_dropped(client: TestClient) -> None:
    FAKE_WF.started.clear()
    assert client.post("/events/intent-created", json=_start("u7")).json()["status"] == "DROP"
    assert FAKE_WF.started == {}


def test_negotiation_end_is_raised_on_the_intent_workflow(client: TestClient) -> None:
    v = view().model_copy(
        update={
            "status": SessionStatus.AGREED,
            "intent_id": "int-1",
            "agreed_price": Money(amount=Decimal("1300")),
        }
    )
    r = client.post(
        "/events/negotiation-ended", json={"data": {"session": v.model_dump(mode="json")}}
    )
    assert r.json() == {"status": "SUCCESS"}
    assert FAKE_WF.events[-1] == ("int-1", "session-ended-neg-test1")


def test_strategic_turn_uses_the_other_shops_offer(client: TestClient) -> None:
    v = view(("seller", MessageType.COUNTER, "1300"), round=6, final=True)
    body = {
        "session": v.model_dump(mode="json") | {"mode": "strategic"},
        "mandate": mandate().model_dump(mode="json"),
        "bestOther": {"amount": "1250", "currency": "TND"},
    }
    assert client.post("/turn", json=body).json()["type"] == "REJECT"
    del body["bestOther"]
    assert client.post("/turn", json=body).json()["type"] == "ACCEPT"
