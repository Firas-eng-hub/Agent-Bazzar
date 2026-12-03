from fastapi.testclient import TestClient

ESCROW = {"dapr-caller-app-id": "escrow-service"}
LOCK = {"escrowId": "esc-1", "userId": "u42", "amount": "1350"}
SETTLE = {"escrowId": "esc-1", "userId": "u42", "shopId": "techzone"}


def balance(client: TestClient, user: str = "u42") -> str:
    amount: str = client.get(f"/wallets/{user}").json()["balance"]["amount"]
    return amount


def test_only_escrow_service_may_move_funds(client: TestClient) -> None:
    assert client.post("/escrow/lock", json=LOCK).status_code == 403
    r = client.post("/escrow/lock", json=LOCK, headers={"dapr-caller-app-id": "buyer-agent"})
    assert r.status_code == 403
    assert balance(client) == "5000.000"


def test_lock_then_release_pays_the_shop_once(client: TestClient) -> None:
    for _ in range(2):  # a retried lock never charges twice (BR-15)
        r = client.post("/escrow/lock", json=LOCK, headers=ESCROW)
        assert r.status_code == 200 and r.json()["state"] == "LOCKED"
    assert balance(client) == "3650.000"
    for _ in range(2):
        r = client.post("/escrow/release", json=SETTLE, headers=ESCROW)
        assert r.json() == {
            "escrowId": "esc-1",
            "state": "RELEASED",
            "amount": {"amount": "1350.000", "currency": "TND"},
        }
    assert balance(client) == "3650.000"
    assert client.post("/escrow/refund", json=SETTLE, headers=ESCROW).status_code == 409


def test_refund_gives_everything_back_and_blocks_release(client: TestClient) -> None:
    client.post("/escrow/lock", json=LOCK, headers=ESCROW)
    for _ in range(2):
        r = client.post("/escrow/refund", json=SETTLE, headers=ESCROW)
        assert r.json()["state"] == "REFUNDED"
    assert balance(client) == "5000.000"
    assert client.post("/escrow/release", json=SETTLE, headers=ESCROW).status_code == 409


def test_refund_without_lock_is_a_noop_and_release_is_refused(client: TestClient) -> None:
    r = client.post("/escrow/refund", json=SETTLE, headers=ESCROW)
    assert r.status_code == 200 and r.json()["state"] == "NONE"
    assert client.post("/escrow/release", json=SETTLE, headers=ESCROW).status_code == 409


def test_lock_more_than_the_balance_is_refused(client: TestClient) -> None:
    body = {**LOCK, "userId": "u7", "amount": "2000.001"}
    assert client.post("/escrow/lock", json=body, headers=ESCROW).status_code == 409
    assert balance(client, "u7") == "2000.000"
