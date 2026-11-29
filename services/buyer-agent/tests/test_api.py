from collections.abc import Iterator
from decimal import Decimal

import pytest
from agentbazaar_common.base import Money
from agentbazaar_common.catalog import AgentCard, ListingOut
from agentbazaar_common.llm import LLMError
from agentbazaar_common.session import OpenSession, SessionStatus, SessionView
from app.api.routes import get_backends
from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient
from helpers import mandate, view


class FakeBackends:
    opened: list[OpenSession] = []

    async def listing(self, listing_id: str) -> ListingOut:
        return ListingOut(
            id=listing_id,
            shop_id="techzone",
            title="ThinkPad T14",
            category="laptops",
            specs={},
            price=Money(amount=Decimal("1490")),
            stock=3,
        )

    async def seller_card(self, shop_id: str, category: str) -> AgentCard | None:
        return AgentCard(
            agent_id=f"seller:{shop_id}",
            shop="TechZone",
            categories=["laptops"],
            endpoint="seller-techzone",
            persona="fast",
            rating=4.2,
        )

    async def open_session(self, req: OpenSession) -> SessionView:
        self.opened.append(req)
        return SessionView(
            **req.model_dump(exclude={"mandate", "buyer_app_id", "seller_app_id"}),
            status=SessionStatus.BUYER_TURN,
            round=1,
        )


class DownTalker:
    async def say(self, task: str, instance_id: str) -> str:
        raise LLMError("down")


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("DAPR_HTTP_PORT", "3500")  # never contacted
    app = create_app(Settings(), talker=DownTalker())
    app.dependency_overrides[get_backends] = FakeBackends
    with TestClient(app) as c:
        yield c


def test_start_opens_a_session_with_the_shop_agent(client: TestClient) -> None:
    body = {"listingId": "tz-t14", "mandate": mandate().model_dump(mode="json")}
    r = client.post("/negotiations", json=body)
    assert r.status_code == 201
    assert r.json()["status"] == "BUYER_TURN" and "mandate" not in r.json()
    req = FakeBackends.opened[-1]
    assert (req.seller_app_id, req.buyer_app_id, req.buyer_id) == (
        "seller-techzone",
        "buyer-agent",
        "u42",
    )


def test_start_refuses_listing_outside_mandate_category(client: TestClient) -> None:
    m = mandate().model_copy(update={"category": "phones"})
    r = client.post(
        "/negotiations", json={"listingId": "tz-t14", "mandate": m.model_dump(mode="json")}
    )
    assert r.status_code == 422


def test_turn_with_llm_down_uses_template(client: TestClient) -> None:
    body = {"session": view().model_dump(mode="json"), "mandate": mandate().model_dump(mode="json")}
    r = client.post("/turn", json=body)
    assert r.status_code == 200
    assert r.json()["type"] == "OFFER" and "1117" in r.json()["text"]


def test_turn_without_mandate_is_refused(client: TestClient) -> None:
    assert client.post("/turn", json={"session": view().model_dump(mode="json")}).status_code == 422
