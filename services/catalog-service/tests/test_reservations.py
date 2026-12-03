import pytest
from agentbazaar_common.escrow import ReservationState as S
from app.domain.stock import StockConflict, transition
from fastapi.testclient import TestClient


def stock(client: TestClient, listing: str = "pr-xps13") -> int:
    n: int = client.get(f"/listings/{listing}").json()["stock"]
    return n


def test_reserve_is_idempotent_and_takes_one_unit(client: TestClient) -> None:
    assert stock(client) == 1
    for _ in range(2):
        r = client.post("/internal/reservations", json={"escrowId": "e1", "listingId": "pr-xps13"})
        assert r.status_code == 200 and r.json()["state"] == "RESERVED"
    assert stock(client) == 0
    r = client.post("/internal/reservations", json={"escrowId": "e2", "listingId": "pr-xps13"})
    assert r.status_code == 409  # last unit already held


def test_release_puts_it_back_once(client: TestClient) -> None:
    client.post("/internal/reservations", json={"escrowId": "e1", "listingId": "pr-xps13"})
    for _ in range(2):
        assert client.post("/internal/reservations/e1/release").json()["state"] == "RELEASED"
    assert stock(client) == 1


def test_confirm_sells_and_blocks_release(client: TestClient) -> None:
    client.post("/internal/reservations", json={"escrowId": "e1", "listingId": "pr-xps13"})
    assert client.post("/internal/reservations/e1/confirm").json()["state"] == "SOLD"
    assert client.post("/internal/reservations/e1/release").status_code == 409
    assert stock(client) == 0


def test_release_of_unknown_escrow_is_a_noop(client: TestClient) -> None:
    r = client.post("/internal/reservations/ghost/release")
    assert r.status_code == 200 and r.json()["state"] == "NONE"


def test_unknown_listing(client: TestClient) -> None:
    r = client.post("/internal/reservations", json={"escrowId": "e1", "listingId": "nope"})
    assert r.status_code == 404


def test_transition_table() -> None:
    assert transition(S.NONE, "reserve", 1).stock_delta == -1
    with pytest.raises(StockConflict):
        transition(S.NONE, "reserve", 0)
    with pytest.raises(StockConflict):
        transition(S.RELEASED, "confirm", 3)
