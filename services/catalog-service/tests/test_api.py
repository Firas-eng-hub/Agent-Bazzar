from app.adapters.seed import listings
from fastapi.testclient import TestClient


def test_three_fixed_shops(client: TestClient) -> None:
    ids = [s["id"] for s in client.get("/shops").json()]
    assert ids == ["medina", "premium", "techzone"]


def test_search_by_category_and_max_price(client: TestClient) -> None:
    body = client.get("/listings", params={"category": "laptops", "maxPrice": "1500"}).json()
    assert {x["id"] for x in body} == {"tz-t14", "tz-lat5420", "md-ideapad5"}
    prices = [x["price"]["amount"] for x in body]
    assert prices == sorted(prices, key=float)


def test_text_search(client: TestClient) -> None:
    assert [x["id"] for x in client.get("/listings", params={"q": "xps"}).json()] == ["pr-xps13"]


def test_get_listing_and_404(client: TestClient) -> None:
    assert client.get("/listings/tz-t14").json()["price"] == {
        "amount": "1490.000",
        "currency": "TND",
    }
    assert client.get("/listings/nope").status_code == 404


def test_agent_registry_filters_by_category(client: TestClient) -> None:
    cards = client.get("/agents", params={"category": "headphones"}).json()
    assert {c["agentId"] for c in cards} == {"seller:medina", "seller:premium"}
    assert cards[0]["endpoint"].startswith("seller-")


def test_floor_prices_never_leak(client: TestClient) -> None:
    """BR-9: floors are secret. Check every public response for the field and the values."""
    items = listings()
    floors = {f"{x.floor_price:.3f}" for x in items} - {f"{x.list_price:.3f}" for x in items}
    for path in ["/shops", "/listings", "/agents", "/listings/tz-t14"]:
        text = client.get(path).text
        assert "floor" not in text.lower()
        assert not [f for f in floors if f in text], path


def test_internal_pricing_only_for_own_shop(client: TestClient) -> None:
    r = client.get("/internal/pricing/tz-t14", params={"shopId": "techzone"})
    assert r.status_code == 200
    assert r.json()["floorPrice"]["amount"] == "1250.000"
    assert client.get("/internal/pricing/tz-t14", params={"shopId": "medina"}).status_code == 404
    assert client.get("/internal/pricing/tz-t14").status_code == 422
