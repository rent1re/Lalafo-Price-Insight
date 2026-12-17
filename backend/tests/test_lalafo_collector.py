"""ml/collect_lalafo.py and ml/clean_listings.py, without network.

fixtures/lalafo_search.html has the structure of a lalafo.kg search page but invented listings:
the real page carries sellers' phones and ids, which must not land in the repository.
"""

import csv
import sys
from pathlib import Path

import pytest

ML = Path(__file__).resolve().parents[2] / "ml"
sys.path.insert(0, str(ML))
import clean_listings  # noqa: E402
import collect_lalafo as lalafo  # noqa: E402
import validate_dataset  # noqa: E402

PAGE = (Path(__file__).parent / "fixtures" / "lalafo_search.html").read_text(encoding="utf-8")
ROBOTS = "User-agent: *\nDisallow: */ajax/*\nDisallow: /api/analytics/\n"


@pytest.fixture(scope="module")
def catalog():
    return lalafo.Catalog()


def rows_from_page(catalog):
    items = lalafo.page_items(PAGE)
    return [r for r in (lalafo.to_row(i, catalog, "2026-12-17") for i in items) if r]


def test_keeps_only_recognized_items_with_stated_condition_and_storage(catalog):
    by_title = {r["title"]: r for r in rows_from_page(catalog)}
    plain = by_title["IPhone 14, Б/у, 128 ГБ, Белый, Зарядное устройство, 84 %"]
    assert (plain["model"], plain["storage_gb"], plain["condition"], plain["price"]) == (
        "iPhone 14", "128", "used", "29500")
    assert plain["source_url"] == "https://lalafo.kg/bishkek/ads/test-listing-id-9001"
    models = {(r["model"], r["storage_gb"], r["condition"]) for r in by_title.values()}
    assert ("iPhone 14 Pro", "128", "used") in models
    assert ("iPhone 14 Pro Max", "256", "used") in models  # «14 про макс» without «iPhone»
    assert ("Galaxy S24 Ultra", "256", "new") in models
    assert ("iPhone 14", "128", "like_new") in models
    titles = " ".join(by_title)
    assert "Plus" not in titles  # iPhone 14 Plus is not iPhone 14 and is not in the catalog
    assert "коробку" not in titles  # no condition stated: not taken
    assert "Чехол" not in titles and "без указания памяти" not in titles


def test_selling_word_is_not_read_as_pro(catalog):
    row = next(r for r in rows_from_page(catalog) if r["title"].startswith("Продаю айфон"))
    assert row["model"] == "iPhone 14"  # «продаю» must not become «pro»


def test_no_personal_data_in_rows(catalog):
    rows = rows_from_page(catalog)
    assert rows and all(set(r) == set(lalafo.COLUMNS) for r in rows)
    text = repr(rows)
    for leaked in ("+996", "0000 000 000", "Seller Name", "img.example", "Звоните", "74.6"):
        assert leaked not in text
    assert all(r["description"] == "" for r in rows)


def test_rows_pass_the_dataset_validator(catalog, tmp_path):
    path = tmp_path / "rows.csv"
    with path.open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, lalafo.COLUMNS)
        writer.writeheader()
        writer.writerows(r for r in rows_from_page(catalog))
    rows, errors = validate_dataset.validate(path)
    # The fixture repeats one listing (VIP); collect() keeps the first, the validator flags it.
    assert len(rows) >= 6 and all("повторяет" in e for e in errors)


class FakeWeb:
    def __init__(self, pages, robots=ROBOTS):
        self.pages, self.robots, self.calls = pages, robots, []

    def __call__(self, url):
        self.calls.append(url)
        if url.endswith("/robots.txt"):
            return 200, self.robots
        return self.pages.pop(0) if self.pages else (200, PAGE)


def test_collect_dedupes_reads_robots_first_and_pauses(catalog):
    web, pauses = FakeWeb([(200, PAGE), (200, PAGE)]), []
    fetcher = lalafo.Fetcher(opener=web, sleep=pauses.append, delay=0.1)
    rows = lalafo.collect(["iPhone 14 128 гб"], 2, fetcher, catalog, "2026-12-17", log=lambda m: None)
    assert web.calls[0] == "https://lalafo.kg/robots.txt"
    assert web.calls[1] == "https://lalafo.kg/kyrgyzstan/q-iphone-14-128"
    assert web.calls[2] == "https://lalafo.kg/kyrgyzstan/q-iphone-14-128?page=2"
    assert len({r["source_url"] for r in rows}) == len(rows)  # the same page twice adds nothing
    assert fetcher.delay == lalafo.MIN_DELAY  # a smaller delay is raised to the minimum
    assert len(pauses) == 2 and all(p <= lalafo.MIN_DELAY for p in pauses)


@pytest.mark.parametrize("status", [403, 429, 503])
def test_stops_on_block_status_and_keeps_what_it_had(catalog, status):
    web = FakeWeb([(200, PAGE), (status, "")])
    fetcher = lalafo.Fetcher(opener=web, sleep=lambda s: None)
    messages = []
    rows = lalafo.collect(["iphone 14", "iphone 13"], 1, fetcher, catalog, "2026-12-17", log=messages.append)
    assert rows and f"HTTP {status}" in messages[0]
    assert len(web.calls) == 3  # robots, page 1, the blocked page: no retry, no next query


def test_stops_on_captcha_page(catalog):
    challenge = "<html><head><title>Just a moment...</title></head></html>"
    fetcher = lalafo.Fetcher(opener=FakeWeb([(200, challenge)]), sleep=lambda s: None)
    messages = []
    assert lalafo.collect(["iphone 14"], 1, fetcher, catalog, log=messages.append) == []
    assert "captcha" in messages[0]


def test_respects_robots_and_request_budget(catalog):
    closed = lalafo.Fetcher(opener=FakeWeb([], robots="User-agent: *\nDisallow: /kyrgyzstan/\n"),
                            sleep=lambda s: None)
    messages = []
    lalafo.collect(["iphone 14"], 1, closed, catalog, log=messages.append)
    assert "robots.txt disallows" in messages[0]
    web = FakeWeb([])
    budget = lalafo.Fetcher(max_requests=3, opener=web, sleep=lambda s: None)
    lalafo.collect(["iphone 14"], 10, budget, catalog, log=lambda m: None)
    assert len(web.calls) == 3


def row(price, url, model="iPhone 14", condition="used", title=None):
    return dict(source_url=url, collected_at="2026-12-17", category="Смартфоны", brand="Apple",
                model=model, storage_gb="128", condition=condition,
                title=title or f"iPhone 14 128 {url}", description="", price=str(price))


def test_clean_drops_reposts_and_outliers():
    rows = [row(p, f"https://lalafo.kg/a/{i}") for i, p in enumerate([29000, 30000, 31000, 28500, 400, 300000])]
    rows.append(row(30000, "https://lalafo.kg/a/1"))  # same link
    rows.append(row(30000, "https://lalafo.kg/a/99", title="iPhone 14 128 https://lalafo.kg/a/1"))  # repost
    kept, report = clean_listings.clean(rows)
    assert report == dict(read=8, mismatch=0, too_cheap=0, same_link=1, reposts=1, outliers=2, kept=4)
    assert sorted(int(r["price"]) for r in kept) == [28500, 29000, 30000, 31000]


def test_network_error_stops_the_run_and_keeps_rows(catalog):
    calls = []

    def flaky(url):
        calls.append(url)
        if url.endswith("/robots.txt"):
            return 200, ROBOTS
        if len(calls) > 2:
            raise lalafo.Blocked(f"network error on {url}: timed out")
        return 200, PAGE

    fetcher = lalafo.Fetcher(opener=flaky, sleep=lambda s: None)
    messages = []
    rows = lalafo.collect(["iphone 14", "iphone 13"], 1, fetcher, catalog, log=messages.append)
    assert rows and "network error" in messages[0] and len(calls) == 3


def test_rows_are_saved_after_each_query_so_a_stop_loses_nothing(catalog):
    saved = []
    fetcher = lalafo.Fetcher(opener=FakeWeb([(200, PAGE), (429, "")]), sleep=lambda s: None)
    lalafo.collect(["iphone 14", "iphone 13"], 1, fetcher, catalog, log=lambda m: None, save=saved.append)
    assert len(saved) == 1 and saved[0]


def test_longer_model_names_are_other_models(catalog):
    assert catalog.match("Google Pixel 9 Pro XL, Новый, 256 ГБ") is None
    assert catalog.match("Google Pixel 9 Pro, Б/у, 128 ГБ")[2] == "Pixel 9 Pro"
    assert catalog.match("Poco X6 Pro 5G, Б/у, 256 ГБ")[2] == "POCO X6 Pro"


def test_clean_rechecks_models_with_the_current_matcher(catalog):
    old = row(63000, "https://lalafo.kg/a/1", model="Pixel 9 Pro", title="Google Pixel 9 Pro XL 256 новый")
    old |= dict(brand="Google")
    good = row(30000, "https://lalafo.kg/a/2", title="iPhone 14 128 б/у")
    kept, report = clean_listings.clean([old, good], catalog.match)
    assert kept == [good] and report["mismatch"] == 1


@pytest.mark.parametrize("title", [
    "Xiaomi, 13 Pro, Б/у, 256 ГБ, цвет - Черный",
    "Redmi, Redmi Note 15 Pro, Б/у, 256 ГБ",
    "Xiaomi, 17 Pro Max, Новый, 256 ГБ",
    "Honor 14 Pro 256 б/у",
])
def test_short_model_names_never_take_another_brand(catalog, title):
    assert catalog.match(title) is None


def test_clean_drops_replicas_far_below_the_catalog_reference(catalog):
    reference = clean_listings.reference_prices(catalog.rows)
    pods = dict(category="Наушники", brand="Apple", model="AirPods Pro 2", storage_gb="")
    replica = row(900, "https://lalafo.kg/a/1", condition="new") | pods
    genuine = row(11000, "https://lalafo.kg/a/2", condition="used") | pods
    broken = row(1500, "https://lalafo.kg/a/3", condition="broken")
    kept, report = clean_listings.clean([replica, genuine, broken], reference=reference)
    assert kept == [genuine, broken] and report["too_cheap"] == 1


@pytest.mark.parametrize("title, expected", [
    ("Apple iPhone 11, белого цвета. Память 128 гб Батарея 100% новая", None),
    ("iPhone 13 128 б/у, акб новый", "used"),
    ("Sony WH1000-XM5, состояние почти новое", "like_new"),
    ("iPhone 15 128 новый, запечатан", "new"),
    ("iPhone 12 64 разбит экран", "broken"),
])
def test_condition_is_about_the_item_not_a_part(title, expected):
    assert lalafo.condition_of(title) == expected


def test_clean_rechecks_conditions():
    wrong = row(20000, "https://lalafo.kg/a/1", condition="new", title="iPhone 14 128 батарея новая")
    kept, report = clean_listings.clean([wrong], condition=lalafo.condition_of)
    assert kept == [] and report["mismatch"] == 1


def ad(title, description="", price=70000, label="Ноутбуки"):
    return dict(title=title, description=description, price=price, currency="KGS", ad_label=label,
                url="/bishkek/ads/x-id-1")


def test_laptop_model_and_storage_from_the_description_are_named_in_the_title(catalog):
    item = ad("Для программирования, Б/у, Apple M2, ОЗУ, RAM: 16 ГБ",
              "Срочно! MacBook Air M2 (16/256), звоните 0700 000 000")
    r = lalafo.to_row(item, catalog, "2026-12-17")
    assert (r["model"], r["storage_gb"], r["condition"]) == ("MacBook Air M2", "256", "used")
    assert r["title"].endswith("· MacBook Air M2 256 ГБ") and r["description"] == ""
    assert "0700" not in repr(r)


@pytest.mark.parametrize("title, model, storage", [
    ('Apple MacBook Air 13" M2 (2022) 8/256 ГБ, б/у', "MacBook Air M2", "256"),
    ("MacBook Air на чипе Apple M2, 8/512, новый", "MacBook Air M2", "512"),
])
def test_screen_sizes_and_filler_words_inside_laptop_names(catalog, title, model, storage):
    r = lalafo.to_row(ad(title), catalog, "2026-12-17")
    assert (r["model"], r["storage_gb"]) == (model, storage)


@pytest.mark.parametrize("title", [
    "Обмен на айфон 13 про, б/у", "Скупка iPhone 14 128 б/у дорого", "Куплю iPhone 15 128 б/у",
])
def test_swaps_and_buy_ups_are_not_prices(catalog, title):
    assert lalafo.to_row(ad(title, label="Мобильные телефоны"), catalog, "2026-12-17") is None


def test_condition_is_never_read_from_the_description(catalog):
    item = ad("Samsung Galaxy A55 128 ГБ", "Идеальный смартфон для тех, кто любит фото", label="Мобильные телефоны")
    assert lalafo.to_row(item, catalog, "2026-12-17") is None


@pytest.mark.parametrize(
    "title, expected",
    [
        ("Apple Watch 9 45mm б/у", ("Смарт-часы", "Apple", "Apple Watch Series 9")),
        ("Apple Watch 6 б/у", None),  # not Galaxy Watch 6: the title names Apple
        ("Galaxy Watch 6 classic б/у", None),  # Classic is another model
        ("PS5 slim б/у", ("Игровые приставки", "Sony", "PlayStation 5")),
        ("PS4 Pro б/у", ("Игровые приставки", "Sony", "PlayStation 4 Pro")),
        ("Айпад 10 поколения 64гб б/у", ("Планшеты", "Apple", "iPad 10")),
        ("Шины Michelin 205/55 R16 б/у", ("Шины", "Michelin", "")),
        ("Toyota Camry на шинах Michelin б/у", None),  # a car, not tyres
        ("Шины Bridgestone с дисками б/у", None),  # tyres with rims
        ("Велосипед Trek Marlin 7 б/у", ("Велосипеды", "Trek", "")),
        ("Коляска Anex m/type б/у", ("Детские коляски", "Anex", "")),
        ("Коляска для велосипеда Trek б/у", None),  # two categories: not sure what it is
    ],
)
def test_new_categories(catalog, title, expected):
    assert catalog.match(title) == expected


def test_brand_only_categories_search_by_word_and_brand(catalog):
    queries = catalog.queries()
    assert "шины Michelin" in queries and "коляска Cybex" in queries
    assert "Apple Watch Series 9" in queries
