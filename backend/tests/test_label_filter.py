from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
from helpers import auth

BASE = dict(category="Смартфоны", brand="Apple", condition="used", title="iPhone")


def test_label_filter_applies_before_paging():
    with TestClient(create_app(Settings(estimator="stub"))) as c:
        # Stub market price is 10 000: 5 000 is below market, 10 000 is fair.
        h = auth(c)
        for i in range(120):
            price = 5000 if i % 3 == 0 else 10000
            assert c.post("/api/listings", json=BASE | {"price": price}, headers=h).status_code == 201
        below = c.get("/api/listings", params={"label": "below_market", "limit": 100})
        assert below.status_code == 200
        rows = below.json()
        assert len(rows) == 40
        assert {r["label"] for r in rows} == {"below_market"}
        tail = c.get(
            "/api/listings", params={"label": "below_market", "limit": 30, "offset": 30}
        ).json()
        assert len(tail) == 10 and tail == rows[30:40]
        assert len(c.get("/api/listings", params={"label": "fair", "limit": 100}).json()) == 80
        assert c.get("/api/listings", params={"label": "overpriced"}).json() == []
        assert c.get("/api/listings", params={"label": "cheap"}).status_code == 422
