"""Scrape public Bishkek electronics catalogs into ml/data/raw/ in ML validation format.

Collects listings from third-party Bishkek websites (enter.kg, myphone.kg — never lalafo.kg),
normalizes fields to match ml/validate_dataset.py (source_url, collected_at, category,
brand, model, storage_gb, condition, title, description, price), and writes to ml/data/raw/.

Usage (from repository root):
    python ml/scrape_bishkek.py
    python ml/scrape_bishkek.py --limit 300 --out ml/data/raw/bishkek_listings.csv
    python ml/validate_dataset.py ml/data/raw/bishkek_listings.csv
"""

from __future__ import annotations

import argparse
import csv
import html
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent
DEFAULT_OUT = ROOT / "data" / "raw" / "bishkek_listings.csv"

COLUMNS = [
    "source_url",
    "collected_at",
    "category",
    "brand",
    "model",
    "storage_gb",
    "condition",
    "title",
    "description",
    "price",
]

ALLOWED_STORAGE = {"64", "128", "256", "512", "1024"}

KNOWN_BRANDS = {
    "apple": "Apple",
    "iphone": "Apple",
    "macbook": "Apple",
    "airpods": "Apple",
    "samsung": "Samsung",
    "galaxy": "Samsung",
    "xiaomi": "Xiaomi",
    "redmi": "Xiaomi",
    "poco": "Xiaomi",
    "google": "Google",
    "pixel": "Google",
    "lenovo": "Lenovo",
    "thinkpad": "Lenovo",
    "ideapad": "Lenovo",
    "legion": "Lenovo",
    "asus": "Asus",
    "vivobook": "Asus",
    "zenbook": "Asus",
    "rog": "Asus",
    "tuf": "Asus",
    "hp": "HP",
    "pavilion": "HP",
    "envy": "HP",
    "victus": "HP",
    "omen": "HP",
    "acer": "Acer",
    "aspire": "Acer",
    "nitro": "Acer",
    "predator": "Acer",
    "dell": "Dell",
    "inspiron": "Dell",
    "xps": "Dell",
    "latitude": "Dell",
    "msi": "MSI",
    "huawei": "Huawei",
    "honor": "Honor",
    "sony": "Sony",
    "jbl": "JBL",
    "marshall": "Marshall",
    "logitech": "Logitech",
    "hyperx": "HyperX",
    "razer": "Razer",
    "steelseries": "SteelSeries",
    "sennheiser": "Sennheiser",
    "beats": "Beats",
    "oneplus": "OnePlus",
    "realme": "Realme",
    "nothing": "Nothing",
    "baseus": "Baseus",
    "anker": "Anker",
    "edifier": "Edifier",
    "hoco": "Hoco",
    "borofone": "Borofone",
    "a4tech": "A4Tech",
    "defender": "Defender",
    "sven": "SVEN",
    "rapoo": "Rapoo",
    "fantech": "Fantech",
    "redragon": "Redragon",
    "ugreen": "Ugreen",
    "philips": "Philips",
    "panasonic": "Panasonic",
    "lg": "LG",
    "gigabyte": "Gigabyte",
    "chuwi": "Chuwi",
    "tecno": "Tecno",
    "infinix": "Infinix",
    "oppo": "Oppo",
    "vivo": "Vivo",
}

USER_AGENT = "LalafoPriceInsightDatasetBuilder/1.0 (+educational hackathon research)"


class ScrapeBlockedError(RuntimeError):
    """Raised when a remote site returns 403/429 or an anti-bot challenge."""


@dataclass(frozen=True)
class ScrapedListing:
    source_url: str
    collected_at: str
    category: str
    brand: str
    model: str
    storage_gb: str
    condition: str
    title: str
    description: str
    price: int

    def to_row(self) -> dict[str, str]:
        return {
            "source_url": self.source_url,
            "collected_at": self.collected_at,
            "category": self.category,
            "brand": self.brand,
            "model": self.model,
            "storage_gb": self.storage_gb,
            "condition": self.condition,
            "title": self.title,
            "description": self.description,
            "price": str(self.price),
        }


def fetch_html(url: str, timeout: float = 15.0) -> str:
    """Fetch a public HTML page, stopping immediately on anti-bot gates."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status in (403, 429):
                raise ScrapeBlockedError(f"Blocked with HTTP {resp.status} at {url}")
            raw = resp.read()
            charset = resp.headers.get_content_charset() or "utf-8"
            text = raw.decode(charset, errors="replace")
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429):
            raise ScrapeBlockedError(f"Blocked with HTTP {exc.code} at {url}") from exc
        raise
    if re.search(r"cf-turnstile|Just a moment|Checking your browser", text, re.IGNORECASE):
        raise ScrapeBlockedError(f"Bot challenge detected at {url}")
    return text


def clean_text(raw_html: str) -> str:
    """Strip HTML tags, decode entities, and collapse whitespace."""
    no_tags = re.sub(r"<[^>]+>", " ", raw_html)
    unescaped = html.unescape(no_tags)
    return " ".join(unescaped.split())


def extract_brand(title: str, explicit_brand: str = "") -> str:
    """Normalize brand name from explicit value or title tokens."""
    if explicit_brand.strip():
        token = explicit_brand.strip()
        return KNOWN_BRANDS.get(token.casefold(), token)
    for word in re.findall(r"[A-Za-zА-Яа-яЁё0-9]+", title):
        mapped = KNOWN_BRANDS.get(word.casefold())
        if mapped:
            return mapped
    words = [w for w in title.split() if re.search(r"[A-Za-zА-Яа-яЁё]", w)]
    return words[0][:80] if words else "Unknown"


def extract_storage_gb(text: str, category: str) -> str:
    """Extract storage capacity matching validate_dataset.STORAGE."""
    if category == "Наушники":
        return ""
    # Prefer explicit SSD/ROM or smartphone capacity; avoid picking RAM like 8GB/16GB/32GB.
    matches = re.findall(r"\b(64|128|256|512|1024|1)\s*(tb|тб|gb|гб)\b", text.casefold())
    candidates: list[str] = []
    for size, unit in matches:
        if size == "1" and unit in ("tb", "тб"):
            candidates.append("1024")
        elif size in ALLOWED_STORAGE and unit in ("gb", "гб"):
            candidates.append(size)
    # In laptop specs, storage (256/512/1024) typically follows RAM, so prefer the largest valid one.
    if not candidates:
        return ""
    return str(max(int(c) for c in candidates))


def extract_model(title: str, brand: str) -> str:
    """Extract a concise model name from the product title."""
    cleaned = re.sub(r"\([^)]*\)", " ", title)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if brand and cleaned.casefold().startswith(brand.casefold()):
        cleaned = cleaned[len(brand) :].strip(" -:/")
    parts = cleaned.split()
    return " ".join(parts[:4])[:80] if parts else title[:80]


def detect_condition(text: str, default: str = "new") -> str:
    """Infer condition from Russian/English keywords."""
    low = text.casefold()
    if any(k in low for k in ("на запчасти", "не работает", "разбит", "сломан")):
        return "broken"
    if any(k in low for k in ("как новый", "в идеале", "идеальное состояние")):
        return "like_new"
    if any(k in low for k in ("б/у", "бу ", " б/у", "подержан")):
        return "used"
    return default


def parse_enter_kg(
    page_html: str, category: str, base_url: str, collected_at: str
) -> list[ScrapedListing]:
    """Parse product rows from enter.kg VirtueMart category HTML."""
    items: list[ScrapedListing] = []
    block_pattern = re.compile(
        r'class="prouct_name"[^>]*>\s*<a\s+href="([^"]+)"[^>]*>(.*?)</a>.*?'
        r'class="price"[^>]*>\s*([\d\s]+)\s*Сом',
        re.DOTALL | re.IGNORECASE,
    )
    for href, raw_title, raw_price in block_pattern.findall(page_html):
        title = clean_text(raw_title)[:160]
        digits = re.sub(r"\D", "", raw_price)
        if not title or not digits:
            continue
        price = int(digits)
        if price <= 0:
            continue
        brand = extract_brand(title)
        model = extract_model(title, brand)
        storage = extract_storage_gb(title, category)
        items.append(
            ScrapedListing(
                source_url=urljoin(base_url, href.strip()),
                collected_at=collected_at,
                category=category,
                brand=brand,
                model=model,
                storage_gb=storage,
                condition=detect_condition(title, default="new"),
                title=title,
                description="",
                price=price,
            )
        )
    return items


def parse_myphone_kg(
    page_html: str, category: str, base_url: str, collected_at: str
) -> list[ScrapedListing]:
    """Parse product cards from myphone.kg catalog HTML."""
    items: list[ScrapedListing] = []
    card_pattern = re.compile(
        r'<div class="title">\s*<h3>\s*<a\s+href="([^"]+)"[^>]*>(.*?)</a>\s*</h3>\s*</div>'
        r'(.*?)<div class="price">(.*?)</div>',
        re.DOTALL | re.IGNORECASE,
    )
    for href, raw_title, params_html, price_html in card_pattern.findall(page_html):
        title = clean_text(raw_title)[:160]
        if not title:
            continue
        price_match = re.search(r'class="price_sp"[^>]*>\s*([\d\s]+)\s*<', price_html)
        if not price_match:
            continue
        price = int(re.sub(r"\D", "", price_match.group(1)))
        if price <= 0:
            continue
        storage_text = clean_text(params_html)
        # Extract first explicit brand token before <br/> if present
        raw_parts = [clean_text(p) for p in re.split(r"<br\s*/?>", raw_title, maxsplit=1)]
        explicit_brand = raw_parts[0] if len(raw_parts) == 2 else ""
        brand = extract_brand(title, explicit_brand)
        model = extract_model(title, brand)
        storage = extract_storage_gb(f"{title} {storage_text}", category)
        full_title = f"{title} {storage}GB".strip()[:160] if storage and storage not in title else title
        items.append(
            ScrapedListing(
                source_url=urljoin(base_url, href.strip()),
                collected_at=collected_at,
                category=category,
                brand=brand,
                model=model,
                storage_gb=storage,
                condition=detect_condition(title, default="new"),
                title=full_title,
                description="",
                price=price,
            )
        )
    return items


DEFAULT_TARGETS = [
    ("myphone.kg", "Смартфоны", "https://www.myphone.kg/ru/catalog/cell", parse_myphone_kg),
    ("myphone.kg", "Смартфоны", "https://www.myphone.kg/ru/catalog/cell?page=2", parse_myphone_kg),
    ("myphone.kg", "Смартфоны", "https://www.myphone.kg/ru/catalog/cell?page=3", parse_myphone_kg),
    ("myphone.kg", "Смартфоны", "https://www.myphone.kg/ru/catalog/cell?page=4", parse_myphone_kg),
    ("enter.kg", "Ноутбуки", "https://enter.kg/computers/noutbuki_bishkek", parse_enter_kg),
    ("enter.kg", "Наушники", "https://enter.kg/naushniki_bishkek", parse_enter_kg),
    ("enter.kg", "Ноутбуки", "https://enter.kg/computers/noutbuki_bishkek/results,101-100", parse_enter_kg),
    ("enter.kg", "Наушники", "https://enter.kg/naushniki_bishkek/results,101-100", parse_enter_kg),
]


def scrape_all(
    *,
    limit: int = 250,
    delay: float = 1.0,
    collected_at: str | None = None,
) -> list[ScrapedListing]:
    """Scrape listings across Bishkek sites with deduplication and polite pauses."""
    day = collected_at or date.today().isoformat()
    seen_urls: set[str] = set()
    results: list[ScrapedListing] = []

    for idx, (site, category, url, parser) in enumerate(DEFAULT_TARGETS):
        if len(results) >= limit:
            break
        if idx > 0 and delay > 0:
            time.sleep(delay)
        try:
            page_html = fetch_html(url)
        except ScrapeBlockedError as exc:
            print(f"[STOP] {site}: {exc}", file=sys.stderr)
            break
        except Exception as exc:
            print(f"[WARN] {site} ({url}): {exc}", file=sys.stderr)
            continue

        parsed = parser(page_html, category, url, day)
        added = 0
        for item in parsed:
            if item.source_url in seen_urls:
                continue
            seen_urls.add(item.source_url)
            results.append(item)
            added += 1
            if len(results) >= limit:
                break
        print(f"[{site}] {category}: +{added} (total {len(results)})")

    return results


def write_csv(rows: list[ScrapedListing], out_path: Path) -> None:
    """Write scraped listings in ml/validate_dataset.py column format."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        for item in rows:
            writer.writerow(item.to_row())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--limit", type=int, default=260, help="Maximum rows to collect")
    parser.add_argument("--delay", type=float, default=1.0, help="Pause in seconds between HTTP requests")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Output CSV path inside ml/data/raw/")
    args = parser.parse_args(argv)

    rows = scrape_all(limit=args.limit, delay=args.delay)
    if not rows:
        print("No listings collected.", file=sys.stderr)
        return 1
    write_csv(rows, args.out)
    print(f"Saved {len(rows)} listings to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
