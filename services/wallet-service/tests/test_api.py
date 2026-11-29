import asyncio
from decimal import Decimal
from pathlib import Path

import pytest
from app.adapters.db import Database
from app.adapters.repo import WalletRepo
from app.domain.ledger import InsufficientFunds
from fastapi.testclient import TestClient
from tests.conftest import PASSWORD


def test_verify_ok(client: TestClient) -> None:
    r = client.post("/auth/verify", json={"email": "buyer@agentbazaar.local", "password": PASSWORD})
    assert r.status_code == 200
    assert r.json() == {"userId": "u42", "name": "Demo Buyer"}


@pytest.mark.parametrize("email", ["buyer@agentbazaar.local", "nobody@x.tn"])
def test_verify_rejects_bad_credentials(client: TestClient, email: str) -> None:
    r = client.post("/auth/verify", json={"email": email, "password": "nope"})
    assert r.status_code == 401


def test_wallet_shows_seeded_balance_and_ledger(client: TestClient) -> None:
    body = client.get("/wallets/u42").json()
    assert body["balance"] == {"amount": "5000.000", "currency": "TND"}
    assert [e["txId"] for e in body["entries"]] == ["seed:u42"]


def test_unknown_wallet_is_404(client: TestClient) -> None:
    assert client.get("/wallets/ghost").status_code == 404


def test_transfer_is_idempotent_and_never_overdraws(client: TestClient, tmp_path: Path) -> None:
    async def scenario() -> None:
        db = Database(f"sqlite+aiosqlite:///{tmp_path}/wallet.db")  # same file the app seeded
        async with db.sessions() as session:
            repo = WalletRepo(session)
            assert await repo.post_transfer("tx-1", "user:u7", "user:u42", Decimal("500"), "t")
            assert not await repo.post_transfer("tx-1", "user:u7", "user:u42", Decimal("500"), "t")
            assert await repo.balance("user:u7") == Decimal("1500")
            with pytest.raises(InsufficientFunds):
                await repo.post_transfer("tx-2", "user:u7", "user:u42", Decimal("1500.001"), "t")
        await db.dispose()

    asyncio.run(scenario())
