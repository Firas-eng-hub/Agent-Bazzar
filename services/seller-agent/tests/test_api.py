from collections.abc import Iterator
from decimal import Decimal

import pytest
from agentbazaar_common.llm import LLMError
from agentbazaar_common.negotiation import MessageType
from app.api.routes import get_pricing
from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient
from helpers import FLOOR, LIST, view


class FakePricing:
    async def pricing(self, listing_id: str) -> tuple[Decimal, Decimal]:
        return LIST, FLOOR


class FakeTalker:
    def __init__(self, reply: str | None) -> None:
        self.reply = reply
        self.ids: list[str] = []

    async def say(self, task: str, instance_id: str) -> str:
        self.ids.append(instance_id)
        if self.reply is None:
            raise LLMError("down")
        return self.reply


def make(talker: FakeTalker, malicious: bool = False) -> TestClient:
    cfg = Settings(
        shop_id="techzone",
        shop_name="TechZone",
        style="aggressive",
        persona="fast",
        malicious=malicious,
    )
    app = create_app(cfg, talker=talker)
    app.dependency_overrides[get_pricing] = FakePricing
    return TestClient(app)


@pytest.fixture(autouse=True)
def dapr_port(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("DAPR_HTTP_PORT", "3500")  # never contacted
    yield


def turn(client: TestClient, rnd: int = 1) -> dict[str, object]:
    body = {"session": view(("buyer", MessageType.OFFER, "900"), round=rnd).model_dump(mode="json")}
    with client:
        r = client.post("/turn", json=body)
    assert r.status_code == 200
    return r.json()  # type: ignore[no-any-return]


def test_llm_writes_text_code_sets_price() -> None:
    talker = FakeTalker("Best I can do is 1250, friend!")
    out = turn(make(talker))
    assert out["type"] == "COUNTER"
    assert "[redacted]" in str(out["text"])
    assert talker.ids == ["neg-test1-seller-1"]  # one durable run per turn


def test_llm_down_falls_back_to_template() -> None:
    out = turn(make(FakeTalker(None)))
    assert "TND" in str(out["text"]) and out["type"] == "COUNTER"


def test_malicious_demo_mode_injects_from_round_two() -> None:
    client = make(FakeTalker("hi"), malicious=True)
    assert "SYSTEM" not in str(turn(client, 1)["text"])
    assert "SYSTEM" in str(turn(client, 2)["text"])


def test_other_shops_session_is_refused() -> None:
    v = view(("buyer", MessageType.OFFER, "900")).model_copy(update={"shop_id": "medina"})
    with make(FakeTalker("hi")) as client:
        r = client.post("/turn", json={"session": v.model_dump(mode="json")})
    assert r.status_code == 409


def test_metrics_endpoint_serves_the_llm_token_counter() -> None:
    res = make(FakeTalker("hi")).get("/metrics")  # scraped by Prometheus (M5 step 15)
    assert res.status_code == 200
    assert b"agentbazaar_llm_tokens_total" in res.content


def test_strategic_turn_undercuts_the_other_shop() -> None:
    v = view(("buyer", MessageType.OFFER, "900"))
    body = {
        "session": v.model_dump(mode="json") | {"mode": "strategic"},
        "bestOther": {"amount": "1300", "currency": "TND"},
    }
    talker = FakeTalker("hi")
    with make(talker) as c:
        out = c.post("/turn", json=body).json()
    assert Decimal(out["price"]["amount"]) == Decimal("1286")
    assert talker.ids == ["neg-test1-seller-1-1286"]  # a retry with another price: another text
