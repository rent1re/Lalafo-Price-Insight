from app.infrastructure.db.users import InMemoryUserRepository
import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings
from app.domain.services import PriceLabeler
from app.domain.value_objects import Condition
from app.application.dto import CreateListingDTO
from app.application.use_cases.create_listing import CreateListing
from app.application.use_cases.estimate_price import EstimatePrice
from app.infrastructure.db.seed import StaticCategories
from app.infrastructure.db.memory import InMemoryListingRepository
from app.infrastructure.ml.stub_estimator import StubEstimator
from helpers import auth
from uuid import uuid4

data = dict(
    category="Смартфоны",
    brand="Apple",
    condition=Condition.USED,
    title="iPhone",
    price=8000,
)


@pytest.mark.parametrize(
    "price,label",
    [(8499, "below_market"), (8500, "fair"), (11500, "fair"), (11501, "overpriced")],
)
def test_thresholds(price, label):
    assert PriceLabeler().label(price, 10000) == label


def test_use_case():
    repo = InMemoryListingRepository()
    result = CreateListing(
        repo,
        EstimatePrice(StubEstimator(), StaticCategories(), PriceLabeler()),
        InMemoryUserRepository(),
    ).execute(CreateListingDTO(**data), uuid4())
    assert result.label == "below_market"
    assert repo.list(None, "", 1, 0) == [result.listing]


@pytest.mark.parametrize("sql", [False, True])
def test_api(sql, tmp_path):
    settings = Settings(
        estimator="stub", database_url=f"sqlite:///{tmp_path/'test.db'}" if sql else ""
    )
    with TestClient(create_app(settings)) as c:
        assert data["category"] in c.get("/api/categories").json()
        assert (
            c.post(
                "/api/estimate", json={k: v for k, v in data.items() if k != "price"}
            ).json()["market_price"]
            == 10000
        )
        h = auth(c)
        for change in [dict(category="UNKNOWN"), dict(price=0), dict(title=" ")]:
            assert c.post("/api/listings", json=data | change, headers=h).status_code == 422
        assert c.get("/api/listings").json() == []
        response = c.post("/api/listings", json=data, headers=h)
        assert response.status_code == 201
        row = response.json()
        assert row["label"] == "below_market"
        assert c.get("/api/listings?q=phone").json() == [row]
        assert c.get("/api/listings?q=%25").json() == []
        url = "/api/listings/" + row["id"]
        assert c.delete(url, headers=h).status_code == 204
        assert c.delete(url, headers=h).status_code == 404


def test_baseline():
    with TestClient(create_app(Settings(estimator="baseline"))) as c:
        estimate = c.post(
            "/api/estimate",
            json=dict(category="Смартфоны", brand="APPLE", condition="new", title="iPhone 13 128"),
        ).json()
        assert estimate["sample_size"] == 5 and estimate["match"] == "model"
        assert estimate["range_min"] <= estimate["market_price"] <= estimate["range_max"]
        # No model named: no average over other models is passed off as this item's price.
        for brand in ("APPLE", "Other"):
            response = c.post(
                "/api/estimate", json=dict(category="Смартфоны", brand=brand, condition="new")
            )
            assert response.status_code == 503
