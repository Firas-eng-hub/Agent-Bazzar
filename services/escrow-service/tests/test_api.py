from collections.abc import Iterator
from typing import Any

import pytest
from agentbazaar_common.escrow import EscrowView
from app.api.routes import get_views
from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient
from helpers import start


class FakeWorkflows:
    def __init__(self) -> None:
        self.started: dict[str, dict[str, Any]] = {}

    async def exists(self, instance_id: str) -> bool:
        return instance_id in self.started

    async def start(self, instance_id: str, data: dict[str, Any]) -> None:
        self.started[instance_id] = data


class NoViews:
    async def view(self, escrow_id: str) -> EscrowView | None:
        return None


@pytest.fixture
def setup(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, FakeWorkflows]]:
    monkeypatch.setenv("DAPR_HTTP_PORT", "3500")  # never contacted
    wfs = FakeWorkflows()
    app = create_app(Settings(), workflows=wfs)
    app.dependency_overrides[get_views] = NoViews
    with TestClient(app) as c:
        yield c, wfs


def test_one_escrow_per_mandate(setup: tuple[TestClient, FakeWorkflows]) -> None:
    client, wfs = setup
    body = start().model_dump(mode="json")
    first = client.post("/escrows", json=body)
    assert first.status_code == 202 and first.json()["escrowId"] == "esc-n1"
    again = client.post("/escrows", json=body)
    assert again.status_code == 200 and again.json()["escrowId"] == "esc-n1"
    assert list(wfs.started) == ["esc-n1"]


def test_mandate_of_another_user_is_refused(setup: tuple[TestClient, FakeWorkflows]) -> None:
    client, wfs = setup
    body = start(sub="u7").model_dump(mode="json")
    assert client.post("/escrows", json=body).status_code == 422
    assert wfs.started == {}


def test_unknown_escrow(setup: tuple[TestClient, FakeWorkflows]) -> None:
    client, _ = setup
    assert client.get("/escrows/esc-nope").status_code == 404
