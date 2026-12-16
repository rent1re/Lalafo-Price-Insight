from fastapi.testclient import TestClient
from app.application.dto import SimilarListing
from app.config import Settings
from app.domain.value_objects import PriceEstimate
from app.infrastructure.ml.similar import RowsSimilarListings
from app.main import create_app
from test_unified_db import ESTIMATE, app_for


def row(title, price, condition="used", brand="Apple", url=""):
    return dict(category="Смартфоны", brand=brand, condition=condition, title=title,
                price=str(price), source_url=url)


def test_quick_sale_price_is_the_lower_edge_of_the_range():
    assert PriceEstimate(60000, 52000, 68000, 40, "high").quick_sale_price == 52000


def test_similar_prefers_same_condition_then_closest_price():
    similar = RowsSimilarListings([
        row("far", 90000),
        row("close new", 60500, condition="new"),
        row("close", 59000, url="https://lalafo.kg/ad/1"),
        row("near", 62000),
        row("other brand", 60000, brand="Samsung"),
    ])
    found = similar.find("Смартфоны", "APPLE", "used", near=60000, limit=3)
    assert found == [
        SimilarListing("close", 59000, "https://lalafo.kg/ad/1"),
        SimilarListing("near", 62000, ""),
        SimilarListing("far", 90000, ""),
    ]
    assert similar.find("Ноутбуки", "Apple", "used", 1, 5) == []


def test_estimate_returns_quick_sale_price_and_five_similar_demo_listings():
    with TestClient(create_app(Settings(estimator="baseline"))) as c:
        body = c.post("/api/estimate", json=ESTIMATE).json()
    assert body["quick_sale_price"] == body["range_min"] < body["market_price"]
    assert len(body["similar"]) == 5
    assert all(set(s) == {"title", "price", "source_url"} for s in body["similar"])
    gaps = [abs(s["price"] - body["market_price"]) for s in body["similar"]]
    assert gaps == sorted(gaps)


def test_similar_comes_from_real_rows_with_links_once_there_are_enough(tmp_path):
    with TestClient(app_for(tmp_path, real_rows=50)) as c:
        body = c.post("/api/estimate", json=ESTIMATE).json()
    assert len(body["similar"]) == 5
    assert all(s["source_url"].startswith("https://lalafo.kg/ad/") for s in body["similar"])
