import csv
from pathlib import Path
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from app.config import Settings
from app.domain.value_objects import ListingSource
from app.infrastructure.db.models import Base
from app.infrastructure.db.repositories import SQLMarketData
from app.infrastructure.db.seed_market import seed
from app.infrastructure.db.session import open_database
from app.main import create_app
from helpers import auth

BACKEND = Path(__file__).resolve().parents[1]
DEMO = BACKEND.parent / "ml/data"
SECRET = "test-secret-0123456789abcdef0123456789"


def migrate(url: str) -> None:
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url)
    config.attributes["configure_logger"] = False
    command.upgrade(config, "head")


def test_migrations_create_the_model_schema(tmp_path):
    url = f"sqlite:///{tmp_path / 'm.db'}"
    migrate(url)
    engine = create_engine(url)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []
    assert {"users", "listings", "alembic_version"} <= set(inspect(engine).get_table_names())


def test_migration_replaces_pre_alembic_listings_table(tmp_path):
    url = f"sqlite:///{tmp_path / 'legacy.db'}"
    engine = create_engine(url)
    with engine.begin() as conn:  # the shape create_all produced before Alembic
        conn.execute(text("CREATE TABLE listings (id CHAR(32) PRIMARY KEY, title VARCHAR)"))
    migrate(url)
    columns = {c["name"] for c in inspect(create_engine(url)).get_columns("listings")}
    assert {"source", "source_url", "owner_id", "model", "storage_gb"} <= columns


def write_real(path: Path, n: int) -> None:
    columns = ["source_url", "collected_at", "category", "brand", "model", "storage_gb",
               "condition", "title", "description", "price"]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, columns)
        w.writeheader()
        for i in range(n):
            w.writerow(dict(source_url=f"https://lalafo.kg/ad/{i}", collected_at="2026-12-17",
                            category="Смартфоны", brand="Apple", model="iPhone 15 Pro Max",
                            storage_gb="256", condition="used", title="iPhone 15 Pro Max 256",
                            description="", price=70000))


def data_dir(tmp_path: Path, real_rows: int) -> Path:
    d = tmp_path / "ml" / "data"
    d.mkdir(parents=True)
    (d / "demo.csv").write_bytes((DEMO / "demo.csv").read_bytes())
    if real_rows:
        write_real(d / "listings.csv", real_rows)
    return d


def test_seed_is_idempotent_and_keeps_sources_apart(tmp_path):
    engine, sessions = open_database(f"sqlite:///{tmp_path / 's.db'}")
    d = data_dir(tmp_path, real_rows=3)
    assert seed(sessions, d) == {"synthetic": 1320, "lalafo": 3}
    assert seed(sessions, d) == {"synthetic": 0, "lalafo": 0}
    market = SQLMarketData(sessions)
    assert market.count(ListingSource.SYNTHETIC) == 1320
    assert market.count(ListingSource.LALAFO) == 3
    assert {r["price"] for r in market.rows(ListingSource.LALAFO)} == {70000}


def app_for(tmp_path, real_rows):
    db = f"sqlite:///{tmp_path / 'app.db'}"
    _, sessions = open_database(db)
    seed(sessions, data_dir(tmp_path, real_rows))
    return create_app(Settings(database_url=db, ml_dir=tmp_path / "ml", jwt_secret=SECRET))


ESTIMATE = dict(category="Смартфоны", brand="Apple", condition="used", title="iPhone 15 Pro Max 256")


def test_estimator_uses_demo_rows_until_enough_real_ones(tmp_path):
    with TestClient(app_for(tmp_path, real_rows=49)) as c:
        body = c.post("/api/estimate", json=ESTIMATE).json()
        assert body["data_source"] == "demo" and body["market_price"] == 60000


def test_estimator_switches_to_real_rows_from_fifty(tmp_path):
    with TestClient(app_for(tmp_path, real_rows=50)) as c:
        body = c.post("/api/estimate", json=ESTIMATE).json()
        assert body["data_source"] == "real"
        assert body["market_price"] == 70000 and body["sample_size"] == 50


def test_user_listings_do_not_feed_the_estimator(tmp_path):
    app = app_for(tmp_path, real_rows=0)
    with TestClient(app) as c:
        h = auth(c)
        for _ in range(30):
            c.post("/api/listings", json=ESTIMATE | {"price": 1}, headers=h)
    with TestClient(app) as c:  # a restart rebuilds the estimator from the database
        assert c.post("/api/estimate", json=ESTIMATE).json()["market_price"] == 60000
        feed = c.get("/api/listings", params={"limit": 100}).json()
        assert len(feed) == 30 and {r["source"] for r in feed} == {"user"}


def test_feed_shows_only_user_listings_while_market_data_still_prices(tmp_path):
    with TestClient(app_for(tmp_path, real_rows=0)) as c:
        assert c.get("/api/listings").json() == []
        assert c.get("/api/listings", params={"label": "fair"}).json() == []
        estimate = c.post("/api/estimate", json=ESTIMATE).json()
        assert estimate["market_price"] == 60000 and len(estimate["similar"]) == 5
        h = auth(c)
        mine = c.post("/api/listings", json=ESTIMATE | {"price": 40000}, headers=h).json()
        feed = c.get("/api/listings", params={"label": "below_market"}).json()
        assert [r["id"] for r in feed] == [mine["id"]]


LAPTOP = dict(category="Ноутбуки", brand="Apple", condition="used", title="MacBook Air M2")


def test_real_data_for_one_category_falls_back_to_demo_for_the_rest(tmp_path):
    with TestClient(app_for(tmp_path, real_rows=50)) as c:  # 50 real rows, all smartphones
        assert c.get("/api/health").json()["data_source"] == "real"
        phone = c.post("/api/estimate", json=ESTIMATE).json()
        assert phone["data_source"] == "real" and phone["market_price"] == 70000
        assert all(s["source_url"] for s in phone["similar"])
        laptop = c.post("/api/estimate", json=LAPTOP)
        assert laptop.status_code == 200, laptop.text
        assert laptop.json()["data_source"] == "demo"
        assert laptop.json()["similar"] and not laptop.json()["similar"][0]["source_url"]
        h = auth(c)
        assert c.post("/api/listings", json=LAPTOP | {"price": 50000}, headers=h).status_code == 201
        for params in ({"category": "Ноутбуки"}, {"label": "fair"}, {}):
            assert c.get("/api/listings", params=params).status_code == 200


def test_exact_demo_model_beats_a_real_category_average(tmp_path):
    # 50 real rows know only iPhone 15 Pro Max; an iPhone 13 would get the real category average.
    with TestClient(app_for(tmp_path, real_rows=50)) as c:
        body = c.post("/api/estimate", json=ESTIMATE | {"title": "iPhone 13 128"}).json()
        assert body["data_source"] == "demo" and body["match"] == "model"
        assert body["market_price"] != 70000
        real = c.post("/api/estimate", json=ESTIMATE).json()
        assert real["data_source"] == "real" and real["match"] == "model"
        unknown = c.post("/api/estimate", json=ESTIMATE | {"title": "Телефон Apple"})
        assert unknown.status_code == 503  # no model named: no invented price


def test_listing_without_enough_data_shows_no_price_and_never_breaks_the_feed(tmp_path):
    with TestClient(app_for(tmp_path, real_rows=0)) as c:
        h = auth(c)
        odd = ESTIMATE | {"brand": "HyperX", "title": "HyperX Cloud III", "price": 9000}
        created = c.post("/api/listings", json=odd, headers=h)
        assert created.status_code == 201, created.text
        assert created.json()["market_price"] is None and created.json()["label"] is None
        priced = c.post("/api/listings", json=ESTIMATE | {"price": 40000}, headers=h).json()
        feed = c.get("/api/listings").json()
        assert {r["id"] for r in feed} == {created.json()["id"], priced["id"]}
        assert [r["id"] for r in c.get("/api/listings", params={"label": "below_market"}).json()] == [priced["id"]]
        page = c.get("/api/listings/" + created.json()["id"]).json()
        assert page["market_price"] is None and page["range_min"] is None and page["similar"] == []
        assert c.post("/api/estimate", json=odd).status_code == 503


def test_estimate_says_which_prices_are_in_the_market(tmp_path):
    with TestClient(app_for(tmp_path, real_rows=50)) as c:
        body = c.post("/api/estimate", json=ESTIMATE | {"price": 70000}).json()
    assert body["market_price"] == 70000 and (body["fair_min"], body["fair_max"]) == (59500, 80500)


def test_feed_sort_and_filters_in_the_database(tmp_path):
    with TestClient(app_for(tmp_path, real_rows=0)) as c:
        h = auth(c)
        for condition, price in (("used", 24000), ("new", 41000), ("used", 18000)):
            body = ESTIMATE | {"condition": condition, "price": price}
            assert c.post("/api/listings", json=body, headers=h).status_code == 201

        def prices(**params):
            return [r["price"] for r in c.get("/api/listings", params=params).json()]

        assert prices(sort="cheap") == [18000, 24000, 41000]
        assert prices(sort="expensive", limit=2) == [41000, 24000]
        assert prices(condition="used", price_min=20000) == [24000]
        assert prices(price_max=24000, sort="expensive") == [24000, 18000]
