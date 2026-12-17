"""Collect Lalafo listings for a search query, politely, into the dataset format.

Usage (from the repository root):
    python ml/collect_lalafo.py "iPhone 14 128 гб" --pages 2
    python ml/collect_lalafo.py --catalog --pages 1          # one query per catalog model
    python ml/collect_lalafo.py ... --out ml/data/raw/lalafo.csv

Collected with written permission of the Lalafo track mentors (see docs/data-collection.md).
Rules, enforced in code, not by convention:
- robots.txt is read first and every URL is checked against it;
- one request at a time, at least MIN_DELAY seconds apart, at most --max-requests per run;
- the run stops on 403, 429, 503, a network error or a captcha / challenge page; no retries,
  nothing tries to get around them;
- only listing facts are kept: link, category, brand, model, storage, condition, title, price.
  No photos, seller names or ids, phone numbers, coordinates or descriptions.
Rows go to ml/data/raw/ (not versioned). Clean them with ml/clean_listings.py, then check them
with ml/validate_dataset.py before they become ml/data/listings.csv.
"""

import argparse
import csv
import json
import re
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
from datetime import date
from pathlib import Path
from urllib.parse import quote

ML = Path(__file__).resolve().parent
BASE = "https://lalafo.kg"
USER_AGENT = "LalafoPriceInsight/1.0 (hackathon price research, permitted by the Lalafo track mentors)"
MIN_DELAY = 1.5
MAX_REQUESTS = 150
COLUMNS = [
    "source_url", "collected_at", "category", "brand", "model",
    "storage_gb", "condition", "title", "description", "price",
]
STORAGE = {"64", "128", "256", "512", "1024"}
# Lalafo categories that are never the item itself.
SKIP_LABELS = re.compile(r"аксессуар|чехл|запчаст|комплектующ|зарядн|кабел|стекл", re.I)
# Russian spellings sellers use for model words; replaced word by word, never inside words
# («продаю» must not turn into «pro даю»).
WORDS = {
    "айфон": "iphone", "айфона": "iphone", "iphon": "iphone", "про": "pro", "макс": "max",
    "плюс": "plus", "мини": "mini", "ультра": "ultra", "галакси": "galaxy",
    "самсунг": "samsung", "редми": "redmi", "поко": "poco", "сяоми": "xiaomi",
    "аирподс": "airpods", "эирподс": "airpods", "макбук": "macbook", "эйр": "air",
    "айпад": "ipad", "ps": "playstation", "пс": "playstation", "плейстейшн": "playstation",
    "плейстейшен": "playstation", "сони": "sony", "иксбокс": "xbox", "нинтендо": "nintendo",
    "вотч": "watch", "часы": "watch", "эпл": "apple",
}
# A model name followed by one of these is a different model (iPhone 14 + Plus = iPhone 14 Plus).
VARIANTS = {"pro", "max", "plus", "mini", "ultra", "fe", "lite", "air", "e", "neo", "xl", "fold", "flip", "classic"}
PREFIXES = {"iphone", "galaxy"}
# Categories whose listings name no model (tyres, bicycles, strollers): a row is the brand and
# the condition, and the title must name the item itself, so a car «на шинах Michelin» or a
# stroller «как велосипед» is not taken. Search queries are «<word> <brand>».
BRAND_ONLY = {
    "Шины": (re.compile(r"шин[аыу]?\b|резин|покрышк", re.I), "шины"),
    "Велосипеды": (re.compile(r"велосипед|\bвелик", re.I), "велосипед"),
    "Детские коляски": (re.compile(r"коляск", re.I), "коляска"),
}
# Tyres sold with rims are a different item.
NOT_THE_ITEM = {"Шины": re.compile(r"диск", re.I)}
# Brand words that make «13 Pro» or «S24» someone else's model, not an iPhone or a Galaxy.
BRANDS = {
    "apple", "iphone", "samsung", "galaxy", "xiaomi", "redmi", "poco", "mi", "note", "google",
    "pixel", "honor", "huawei", "realme", "tecno", "infinix", "oppo", "vivo", "oneplus", "nokia",
    "motorola", "zte", "nothing", "itel", "meizu", "asus", "sony", "lenovo",
}
PHONE = re.compile(r"(?:\+?996|0)[\s\-()]*\d(?:[\s\-()]*\d){7,}")


class Blocked(Exception):
    """The site said stop (403, 429, 503, captcha): the run ends, nothing is retried."""


# Screen sizes between model words: «MacBook Air 13" M2», «15-inch MacBook Air».
SCREEN = re.compile(r"\b\d{2}(?:[.,]\d)?\s*(?:\"|″|”|''|-?\s*inch\w*|дюйм\w*)", re.I)
# Words sellers put inside a model name that do not change it: «MacBook Air на чипе Apple M2».
FILLER = {"apple", "на", "чипе", "чип", "chip", "series"}
# Not an item for sale at a price: swaps, buy-ups, jobs, repairs.
NOT_A_SALE = re.compile(r"обмен|скупк|скупаю|куплю|требуется|ремонт|аренд", re.I)


def tokens(text: str) -> list[str]:
    text = SCREEN.sub(" ", text.casefold().replace("ё", "е")).replace("+", " plus ")
    words = re.findall(r"[a-z]+|\d+|[а-я]+", text)
    return [w for w in (WORDS.get(w, w) for w in words) if w not in FILLER]


def storage_of(text: str) -> str:
    text = text.casefold()
    match = re.search(r"\b(1|2)\s*(?:tb|тб)\b", text)
    if match:
        return "1024" if match.group(1) == "1" else ""
    match = re.search(r"\b\d{1,2}\s*(?:gb|гб)?\s*/\s*(128|256|512|1024)\b", text)  # RAM/SSD: «8/256»
    if match:
        return match.group(1)
    for match in re.finditer(r"\b(64|128|256|512|1024)\s*(?:gb|гб|g|г)?\b", text):
        return match.group(1)
    return ""


def condition_of(title: str) -> str | None:
    """Only what the seller states; None when the title does not say."""
    t = title.casefold().replace("ё", "е")
    # «батарея новая», «экран новый» describe a part, not the item.
    t = re.sub(r"(батаре\w*|акб|аккумулятор\w*|акум\w*|экран\w*|дисплей\w*|корпус\w*|стекл\w*)"
               r"[\s\d%,.:-]*нов\w*", " ", t)
    if re.search(r"на запчасти|разбит|не работает|не включается|битый|сломан", t):
        return "broken"
    if re.search(r"\bб\s*/\s*у\b|\bбу\b|\bб\.у\.?|\bused\b", t):
        return "used"
    if re.search(r"идеальн|как нов|почти нов|в идеале|\bидеал\b", t):
        return "like_new"
    if re.search(r"\bнов(ый|ая|ое|ые)\b|запечатан|не распакован|\bnew\b", t):
        return "new"
    return None


class Catalog:
    """Models we estimate, from ml/data/catalog.csv; matches a title to one of them."""

    def __init__(self, path: Path = ML / "data" / "catalog.csv"):
        with path.open(encoding="utf-8-sig", newline="") as source:
            self.rows = list(csv.DictReader(source))
        self.models, self.brands = {}, []
        for row in self.rows:
            key = (row["category"], row["brand"], row["model"])
            self.models.setdefault(key, set()).add(row["storage_gb"])
            if not row["model"]:
                self.brands.append((tokens(row["brand"]), key))
        # Longest names first: «iPhone 14 Pro Max» before «iPhone 14 Pro» before «iPhone 14».
        self.names = sorted(
            ((tokens(model), key) for key in self.models for model in [key[2]] if model),
            key=lambda item: -len(item[0]),
        )

    def queries(self) -> list[str]:
        seen, out = set(), []
        for row in self.rows:
            if row["model"]:
                q = f"{row['model']} {row['storage_gb']}".strip()
            else:
                q = f"{BRAND_ONLY[row['category']][1]} {row['brand']}"
            if q not in seen:
                seen.add(q)
                out.append(q)
        return out

    def match(self, title: str):
        words = tokens(title)
        # Filler words («apple») are dropped from tokens, but they still name a brand.
        named = set(words) | set(re.findall(r"[a-z]+", title.casefold()))
        for name, key in self.names:
            # «14 про макс» means an iPhone only when the title names no brand at all.
            short = name[0] in PREFIXES and len(name) > 2 and not BRANDS & named
            for alias in (name, name[1:] if short else None):
                if not alias:
                    continue
                for i in range(len(words) - len(alias) + 1):
                    if words[i : i + len(alias)] != alias:
                        continue
                    following = words[i + len(alias)] if i + len(alias) < len(words) else ""
                    if following in VARIANTS:
                        continue
                    return key
        return self.match_brand(title, words)

    def match_brand(self, title: str, words: list[str]):
        """A brand-only category: the title names one such item and exactly one known brand."""
        items = [c for c, (word, _) in BRAND_ONLY.items() if word.search(title)]
        if len(items) != 1:
            return None  # «коляска для велосипеда»: not sure what is sold
        found = {
            key
            for brand, key in self.brands
            if BRAND_ONLY[key[0]][0].search(title)
            and not (key[0] in NOT_THE_ITEM and NOT_THE_ITEM[key[0]].search(title))
            and any(words[i : i + len(brand)] == brand for i in range(len(words)))
        }
        return found.pop() if len(found) == 1 else None


def page_items(html: str) -> list[dict]:
    """Listing objects embedded in a Lalafo search page (Next.js __NEXT_DATA__)."""
    if re.search(r"<title>\s*Just a moment|cf-chl-|\"isCaptchaRequired\"\s*:\s*true", html):
        raise Blocked("captcha or challenge page")
    match = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not match:
        raise ValueError("no __NEXT_DATA__ on the page: the layout changed")
    data = json.loads(match.group(1))
    items = []
    for query in data["props"]["pageProps"].get("dehydratedState", {}).get("queries", []):
        state = query.get("state", {}).get("data")
        if isinstance(state, dict) and "pages" in state:
            for page in state["pages"]:
                items += page.get("items", [])
    return items


def to_row(item: dict, catalog: Catalog, today: str) -> dict | None:
    """One dataset row from a listing, or None if it is not a recognizable item for sale."""
    price, url, title = item.get("price"), item.get("url"), (item.get("title") or "").strip()
    if not url or not title or item.get("currency") != "KGS":
        return None
    if not isinstance(price, int) or price <= 0:
        return None
    if SKIP_LABELS.search(item.get("ad_label") or "") or NOT_A_SALE.search(title):
        return None
    # Lalafo builds some titles from form fields («Для программирования, Б/у, Apple M2, ОЗУ…»):
    # then the model and storage are only in the description. It is read, never stored.
    description = PHONE.sub("", item.get("description") or "")[:400]
    key = catalog.match(title)
    from_description = key is None
    if from_description:
        key = catalog.match(description[:150])
    if key is None:
        return None
    category, brand, model = key
    sizes = catalog.models[key]
    storage = storage_of(title) or storage_of(description)
    from_description = from_description or (sizes != {""} and not storage_of(title))
    if sizes != {""} and storage not in STORAGE:
        return None  # a phone or laptop without stated storage: the price says too little
    if sizes == {""}:
        storage = ""
    condition = condition_of(title)
    if condition is None:
        return None
    title = re.sub(r"\s+", " ", PHONE.sub("", title)).strip()[:200]
    if from_description:
        # Keep the dataset self-checking: the title then names what was read from the description.
        title = f"{title} · {model}" + (f" {storage} ГБ" if storage else "")
    return dict(
        source_url=BASE + url.split("?")[0], collected_at=today, category=category,
        brand=brand, model=model, storage_gb=storage, condition=condition,
        title=title, description="", price=str(price),
    )


class Fetcher:
    """One polite HTTP client per run: robots.txt, pause, request budget, stop signals."""

    def __init__(self, max_requests=MAX_REQUESTS, delay=MIN_DELAY, opener=None, sleep=time.sleep):
        self.max_requests = max_requests
        self.delay = max(delay, MIN_DELAY)
        self.opener = opener or self._open
        self.sleep = sleep
        self.made = 0
        self.last = None
        self.robots = None

    @staticmethod
    def _open(url: str) -> tuple[int, str]:
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.status, response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as error:
            return error.code, ""
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            # A slow or failing site: stop the run and keep what was collected, never hammer it.
            raise Blocked(f"network error on {url}: {error}") from None

    def _get(self, url: str) -> str:
        if self.made >= self.max_requests:
            raise Blocked(f"request budget of {self.max_requests} used up")
        if self.last is not None:
            wait = self.delay - (time.monotonic() - self.last)
            if wait > 0:
                self.sleep(wait)
        self.made += 1
        status, body = self.opener(url)
        self.last = time.monotonic()
        if status in (403, 429, 503):
            raise Blocked(f"HTTP {status} on {url}")
        if status != 200:
            raise Blocked(f"unexpected HTTP {status} on {url}")
        return body

    def get(self, url: str) -> str:
        if self.robots is None:
            self.robots = urllib.robotparser.RobotFileParser()
            self.robots.parse(self._get(BASE + "/robots.txt").splitlines())
        if not self.robots.can_fetch(USER_AGENT, url):
            raise Blocked(f"robots.txt disallows {url}")
        return self._get(url)


def search_url(query: str, page: int) -> str:
    words = [w for w in tokens(query) if w not in {"gb", "гб", "tb", "тб", "g", "г"}]
    slug = quote("-".join(words) or query)
    return f"{BASE}/kyrgyzstan/q-{slug}" + (f"?page={page}" if page > 1 else "")


def collect(queries, pages, fetcher, catalog, today=None, log=print, save=None) -> list[dict]:
    """Rows for all queries; save(rows) after each query keeps them if the run stops later."""
    today = today or date.today().isoformat()
    rows, seen = [], set()
    stats = dict(items=0, kept=0)
    try:
        for query in queries:
            start = len(rows)
            for page in range(1, pages + 1):
                items = page_items(fetcher.get(search_url(query, page)))
                stats["items"] += len(items)
                for item in items:
                    row = to_row(item, catalog, today)
                    if row and row["source_url"] not in seen:
                        seen.add(row["source_url"])
                        rows.append(row)
                if not items:
                    break
            if save:
                save(rows[start:])
    except Blocked as stop:
        log(f"Остановлено: {stop}")
    stats["kept"] = len(rows)
    log(f"Запросов: {fetcher.made}, объявлений просмотрено: {stats['items']}, взято: {stats['kept']}")
    return rows


def merge(out: Path, rows: list[dict]) -> int:
    """Append new rows to the CSV, one row per listing link."""
    existing = []
    if out.exists():
        with out.open(encoding="utf-8-sig", newline="") as source:
            existing = list(csv.DictReader(source))
    urls = {r["source_url"] for r in existing}
    fresh = [r for r in rows if r["source_url"] not in urls]
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, COLUMNS)
        writer.writeheader()
        writer.writerows(existing + fresh)
    return len(fresh)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("queries", nargs="*", help="поисковые запросы, например «iPhone 14 128 гб»")
    parser.add_argument("--catalog", action="store_true", help="по запросу на каждую модель каталога")
    parser.add_argument("--pages", type=int, default=1)
    parser.add_argument("--max-requests", type=int, default=MAX_REQUESTS)
    parser.add_argument("--delay", type=float, default=MIN_DELAY)
    parser.add_argument("--out", type=Path, default=ML / "data" / "raw" / "lalafo.csv")
    args = parser.parse_args(argv)
    catalog = Catalog()
    queries = args.queries + (catalog.queries() if args.catalog else [])
    if not queries:
        parser.error("нужен запрос или --catalog")
    fetcher = Fetcher(min(args.max_requests, MAX_REQUESTS), args.delay)
    added = []
    collect(queries, max(1, args.pages), fetcher, catalog, save=lambda rows: added.append(merge(args.out, rows)))
    print(f"Новых строк в {args.out}: {sum(added)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
