import jwt
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from fastapi.testclient import TestClient
from tests.conftest import FakePublisher

DRAFT = {"userId": "u42", "category": "laptops", "maxAmount": "1500", "ttlHours": 24}


def _issue(client: TestClient) -> dict[str, object]:
    r = client.post("/mandates", json=DRAFT)
    assert r.status_code == 201
    body: dict[str, object] = r.json()
    return body


def test_issue_returns_an_unsigned_draft(client: TestClient) -> None:
    body = _issue(client)
    assert body["status"] == "DRAFT" and body["jws"] is None
    m = body["mandate"]
    assert isinstance(m, dict)
    assert m["sub"] == "u42" and m["maxAmount"] == "1500.000" and m["intentId"].startswith("int-")


def test_unknown_user_cannot_get_a_mandate(client: TestClient) -> None:
    assert client.post("/mandates", json={**DRAFT, "userId": "ghost"}).status_code == 404


def test_approve_signs_with_ed25519_and_is_idempotent(
    client: TestClient, publisher: FakePublisher
) -> None:
    m = _issue(client)["mandate"]
    assert isinstance(m, dict)
    r = client.post(f"/mandates/{m['intentId']}/approve", json={"userId": "u42"})
    assert r.status_code == 200 and r.json()["status"] == "APPROVED"
    jws = r.json()["jws"]
    pem = client.get("/mandates/public-key").json()["publicKeyPem"]
    claims = jwt.decode(jws, load_pem_public_key(pem.encode()), algorithms=["EdDSA"])  # type: ignore[arg-type]
    assert claims == m
    again = client.post(f"/mandates/{m['intentId']}/approve", json={"userId": "u42"})
    assert again.json()["jws"] == jws
    assert [t for t, _ in publisher.sent] == ["mandate.issued"]


def test_another_user_cannot_see_or_approve_my_mandate(client: TestClient) -> None:
    m = _issue(client)["mandate"]
    assert isinstance(m, dict)
    iid = m["intentId"]
    assert client.post(f"/mandates/{iid}/approve", json={"userId": "u7"}).status_code == 404
    assert client.get(f"/mandates/{iid}", params={"user_id": "u7"}).status_code == 404
    assert client.get(f"/mandates/{iid}", params={"user_id": "u42"}).status_code == 200


def test_user_lookup(client: TestClient) -> None:
    body = client.get("/users/u42").json()
    assert body == {"userId": "u42", "name": "Demo Buyer", "email": "buyer@agentbazaar.local"}
