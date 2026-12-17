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
    assert report == dict(read=8, same_link=1, reposts=1, outliers=2, kept=4)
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
