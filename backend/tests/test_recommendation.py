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


def test_similar_diversifies_sites_and_matches_model():
    rows = [
        row("Apple iPhone 15 128GB", 65000, condition="new", url="https://www.myphone.kg/1"),
        row("Apple iPhone 15 128GB Blue", 65500, condition="new", url="https://www.myphone.kg/2"),
        row("Apple iPhone 15 128GB Black", 66000, condition="new", url="https://softech.kg/1"),
        row("Apple iPhone 15 256GB", 72000, condition="new", url="https://www.kivano.kg/1"),
        row("Apple iPhone 15 Plus", 78000, condition="new", url="https://enter.kg/1"),
    ]
    found = RowsSimilarListings(rows).find(
        "Смартфоны", "Apple", "used", near=55000, limit=4, title="iPhone 15 128"
    )
    hosts = {s.source_url.split("/")[2].removeprefix("www.") for s in found}
    assert hosts == {"myphone.kg", "softech.kg", "kivano.kg", "enter.kg"}


def test_baseline_scales_condition_when_real_catalog_only_has_new():
    from app.infrastructure.ml.baseline_estimator import BaselineEstimator

    est = BaselineEstimator(
        [
            dict(
                category="Смартфоны",
                brand="Apple",
                model="iPhone 15",
                storage_gb="128",
                condition="new",
                title="Apple iPhone 15 128GB",
                description="",
                price="75000",
            )
        ]
    )
    used = est.estimate("Смартфоны", "Apple", "used", "iPhone 15 128")
    assert used.market_price == 60000
    like_new = est.estimate("Смартфоны", "Apple", "like_new", "iPhone 15 128")
    assert like_new.market_price == 67200


def test_live_market_tracker_caches_and_enriches_estimate():
    from app.application.dto import EstimatePriceDTO
    from app.application.use_cases.estimate_price import EstimatePrice
    from app.domain.services import PriceLabeler
    from app.domain.value_objects import Condition
    from app.infrastructure.db.seed import StaticCategories
    from app.infrastructure.ml.live_tracker import SiteLiveMarketTracker
    from app.infrastructure.ml.stub_estimator import StubEstimator

    calls = []

    def fake_fetch(url, timeout=4.5):
        calls.append(url)
        if "myphone.kg" in url:
            return """
            <div class="title"><h3><a href="/ru/catalog/cell/i500/pixel_9">Google<br/> Pixel 9 128GB</a></h3></div>
            <div class="price"><span class="price_sp">62 500</span></div>
            """
        if "softech.kg" in url:
            return """
            <a href="https://softech.kg/pixel-9-128/" class="ds-module-title fw-500">Смартфон Google Pixel 9 128GB</a>
            <div class="ds-price-new">63 500сом</div>
            """
        return ""

    tracker = SiteLiveMarketTracker(ttl_seconds=60.0, fetch_fn=fake_fetch)
    saved = []
    uc = EstimatePrice(
        StubEstimator(),
        StaticCategories(),
        PriceLabeler(),
        tracker=tracker,
        on_live_rows=saved.append,
    )
    dto = EstimatePriceDTO(
        category="Смартфоны",
        brand="Google",
        condition=Condition.USED,
        title="Pixel 9 128",
        price=48000,
    )
    view = uc.quote(dto)
    assert view.data_source.value == "real"
    # new (62500 & 63500 -> median 63000) * 0.80 (used/new) = 50400
    assert view.estimate.market_price == 50400
    assert {s.source_url for s in view.similar} == {
        "https://www.myphone.kg/ru/catalog/cell/i500/pixel_9",
        "https://softech.kg/pixel-9-128/",
    }
    assert len(saved) == 1 and len(saved[0]) == 2
    first_call_count = len(calls)
    # Cached hit skips network calls
    uc.quote(dto)
    assert len(calls) == first_call_count
