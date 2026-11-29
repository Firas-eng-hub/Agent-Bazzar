from collections.abc import Iterator
from decimal import Decimal

import pytest
from agentbazaar_common.base import Money
from agentbazaar_common.dapr import DaprInvokeError
from agentbazaar_common.wallet import Credentials, VerifiedUser, WalletOut
from app.api.deps import get_catalog, get_wallet
from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient


class FakeWallet:
    async def verify(self, creds: Credentials) -> VerifiedUser | None:
        ok = creds.email == "buyer@agentbazaar.local" and creds.password == "pw"
        return VerifiedUser(user_id="u42", name="Demo Buyer") if ok else None

    async def wallet(self, user_id: str) -> WalletOut:
        return WalletOut(user_id=user_id, balance=Money(amount=Decimal("5000")), entries=[])


class FakeCatalog:
    async def listing(self, listing_id: str) -> None:
        raise DaprInvokeError(404 if listing_id == "nope" else 500, "")


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("DAPR_HTTP_PORT", "3500")  # never contacted: backends are faked
    app = create_app(Settings(jwt_secret="t" * 32))
    app.dependency_overrides[get_wallet] = FakeWallet
    app.dependency_overrides[get_catalog] = FakeCatalog
    with TestClient(app) as c:
        yield c


def login(client: TestClient, password: str = "pw") -> int | str:
    r = client.post("/auth/login", json={"email": "buyer@agentbazaar.local", "password": password})
    return r.json()["accessToken"] if r.status_code == 200 else r.status_code


def test_login_then_wallet(client: TestClient) -> None:
    token = login(client)
    r = client.get("/wallet", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["userId"] == "u42"
    assert r.json()["balance"]["amount"] == "5000"


def test_bad_password_is_401(client: TestClient) -> None:
    assert login(client, "wrong") == 401


@pytest.mark.parametrize("header", [None, "Bearer garbage"])
def test_wallet_requires_valid_token(client: TestClient, header: str | None) -> None:
    headers = {"Authorization": header} if header else {}
    assert client.get("/wallet", headers=headers).status_code == 401


def test_upstream_404_passes_through_and_500_becomes_502(client: TestClient) -> None:
    assert client.get("/listings/nope").status_code == 404
    assert client.get("/listings/boom").status_code == 502
