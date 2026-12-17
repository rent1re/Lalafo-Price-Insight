from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import html
import re
import threading
import time
import urllib.error
from urllib.parse import quote_plus, urljoin, urlsplit
import urllib.request

from app.application.ports import LiveMarketTracker

USER_AGENT = "LalafoPriceInsightTracker/1.0 (+live price comparison)"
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
    "lg": "LG",
    "gigabyte": "Gigabyte",
    "tecno": "Tecno",
    "infinix": "Infinix",
    "oppo": "Oppo",
    "vivo": "Vivo",
}

ACCESSORY_WORDS = (
    "чехол",
    "бампер",
    "стекло",
    "пленка",
    "плёнка",
    "кабель",
    "переходник",
    "адаптер",
    "зарядное",
    "аккумулятор",
    "батарея",
    "блок питания",
    "подставка",
    "сумка",
    "рюкзак",
    "держатель",
    "ремешок",
    "амбушюр",
)

MIN_CATEGORY_PRICE = {
    "Смартфоны": 4000,
    "Ноутбуки": 12000,
    "Наушники": 500,
}

CATEGORY_URL_NOISE = {
    "Смартфоны": ("noutbuk", "laptop", "naushnik", "headphone"),
    "Ноутбуки": ("smartfon", "iphone", "galaxy-s", "galaxy-a", "redmi-", "naushnik"),
    "Наушники": ("smartfon", "noutbuk", "laptop"),
}


class _Blocked(RuntimeError):
    pass


def _clean(raw_html: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", raw_html)).split())


def _extract_brand(title: str, explicit: str = "") -> str:
    if explicit.strip():
        t = explicit.strip()
        return KNOWN_BRANDS.get(t.casefold(), t)
    for word in re.findall(r"[A-Za-zА-Яа-яЁё0-9]+", title):
        if word.casefold() in KNOWN_BRANDS:
            return KNOWN_BRANDS[word.casefold()]
    words = [w for w in title.split() if re.search(r"[A-Za-zА-Яа-яЁё]", w)]
    return words[0][:80] if words else "Unknown"


def _extract_storage(text: str, category: str) -> str:
    if category == "Наушники":
        return ""
    found = []
    for size, unit in re.findall(r"\b(64|128|256|512|1024|1)\s*(tb|тб|gb|гб)\b", text.casefold()):
        if size == "1" and unit in ("tb", "тб"):
            found.append("1024")
        elif size in ALLOWED_STORAGE and unit in ("gb", "гб"):
            found.append(size)
    return str(max(map(int, found))) if found else ""


def _extract_model(title: str, brand: str) -> str:
    cleaned = re.sub(r"\([^)]*\)", " ", title)
    cleaned = re.sub(
        r"^(?:Смартфон|Телефон|Мобильный телефон|Ноутбук|Ультрабук|Беспроводные наушники|Наушники|Гарнитура)\s+",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\b\d+(?:gb|гб|tb|тб)\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = " ".join(cleaned.split())
    if brand and cleaned.casefold().startswith(brand.casefold()):
        cleaned = cleaned[len(brand) :].strip(" -:/")
    parts = cleaned.split()
    return " ".join(parts[:4])[:80] if parts else title[:80]


def _detect_condition(title: str) -> str:
    low = title.casefold()
    if any(k in low for k in ("на запчасти", "не работает", "разбит", "сломан")):
        return "broken"
    if any(k in low for k in ("как новый", "в идеале", "идеальное состояние")):
        return "like_new"
    if any(k in low for k in ("б/у", "бу ", " б/у", "подержан")):
        return "used"
    return "new"


def _fetch(url: str, timeout: float = 4.5) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status in (403, 429):
                raise _Blocked(url)
            raw = resp.read()
            charset = resp.headers.get_content_charset() or "utf-8"
            text = raw.decode(charset, errors="replace")
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429):
            raise _Blocked(url) from exc
        raise
    if re.search(r"cf-turnstile|Just a moment|Checking your browser", text, re.IGNORECASE):
        raise _Blocked(url)
    return text


def _build_row(
    *,
    href: str,
    title_html: str,
    price_raw: str,
    category: str,
    base_url: str,
    explicit_brand: str = "",
    spec_text: str = "",
) -> dict | None:
    title = _clean(title_html)[:160]
    if not title:
        return None
    low = title.casefold()
    if any(w in low for w in ACCESSORY_WORDS):
        return None
    digits = re.sub(r"\D", "", price_raw)
    if not digits:
        return None
    price = int(digits)
    if price < MIN_CATEGORY_PRICE.get(category, 1):
        return None
    source_url = urljoin(base_url, href.strip())
    low_url = source_url.casefold()
    if any(noise in low_url for noise in CATEGORY_URL_NOISE.get(category, ())):
        return None
    brand = _extract_brand(title, explicit_brand)
    storage = _extract_storage(f"{title} {spec_text}", category)
    full_title = (
        f"{title} {storage}GB".strip()[:160] if storage and storage not in title else title
    )
    return {
        "source_url": source_url,
        "category": category,
        "brand": brand,
        "model": _extract_model(title, brand),
        "storage_gb": storage,
        "condition": _detect_condition(title),
        "title": full_title,
        "description": "",
        "price": price,
    }


def _parse_enter(page_html: str, category: str, base_url: str) -> list[dict]:
    pat = re.compile(
        r'class="prouct_name"[^>]*>\s*<a\s+href="([^"]+)"[^>]*>(.*?)</a>.*?'
        r'class="price"[^>]*>\s*([\d\s]+)\s*Сом',
        re.DOTALL | re.IGNORECASE,
    )
    rows = []
    for href, title_html, price_raw in pat.findall(page_html):
        row = _build_row(
            href=href, title_html=title_html, price_raw=price_raw, category=category, base_url=base_url
        )
        if row:
            rows.append(row)
    return rows


def _parse_myphone(page_html: str, category: str, base_url: str) -> list[dict]:
    pat = re.compile(
        r'<div class="title">\s*<h3>\s*<a\s+href="([^"]+)"[^>]*>(.*?)</a>\s*</h3>\s*</div>'
        r'(.*?)<div class="price">(.*?)</div>',
        re.DOTALL | re.IGNORECASE,
    )
    rows = []
    for href, title_html, params_html, price_html in pat.findall(page_html):
        pm = re.search(r'class="price_sp"[^>]*>\s*([\d\s]+)\s*<', price_html)
        if not pm:
            continue
        parts = [_clean(p) for p in re.split(r"<br\s*/?>", title_html, maxsplit=1)]
        explicit = parts[0] if len(parts) == 2 else ""
        row = _build_row(
            href=href,
            title_html=title_html,
            price_raw=pm.group(1),
            category=category,
            base_url=base_url,
            explicit_brand=explicit,
            spec_text=_clean(params_html),
        )
        if row:
            rows.append(row)
    return rows


def _parse_kivano(page_html: str, category: str, base_url: str) -> list[dict]:
    pat = re.compile(
        r'<div class="listbox_title oh">\s*<strong>\s*<a\s+href="([^"]+)"[^>]*>(.*?)</a>'
        r'.*?<div class="listbox_price text-center">\s*<strong>\s*([\d\s]+)\s*сом',
        re.DOTALL | re.IGNORECASE,
    )
    rows = []
    for href, title_html, price_raw in pat.findall(page_html):
        row = _build_row(
            href=href, title_html=title_html, price_raw=price_raw, category=category, base_url=base_url
        )
        if row:
            rows.append(row)
    return rows


def _parse_softech(page_html: str, category: str, base_url: str) -> list[dict]:
    pat = re.compile(
        r'<a\s+href="([^"]+)"\s+class="ds-module-title[^"]*"[^>]*>(.*?)</a>'
        r'.*?<div class="ds-price-new[^"]*">\s*([\d\s]+)\s*сом',
        re.DOTALL | re.IGNORECASE,
    )
    rows = []
    for href, title_html, price_raw in pat.findall(page_html):
        row = _build_row(
            href=href, title_html=title_html, price_raw=price_raw, category=category, base_url=base_url
        )
        if row:
            rows.append(row)
    return rows


CATALOG_SOURCES = [
    ("myphone.kg", "Смартфоны", "https://www.myphone.kg/ru/catalog/cell", "page", _parse_myphone),
    ("softech.kg", "Смартфоны", "https://softech.kg/phones/apple-smartphone/", "page", _parse_softech),
    ("softech.kg", "Смартфоны", "https://softech.kg/phones/smartfony-samsung/", "page", _parse_softech),
    ("softech.kg", "Смартфоны", "https://softech.kg/phones/xiaomiphones/", "page", _parse_softech),
    ("enter.kg", "Ноутбуки", "https://enter.kg/computers/noutbuki_bishkek", "virtuemart", _parse_enter),
    ("kivano.kg", "Ноутбуки", "https://www.kivano.kg/noutbuki", "page", _parse_kivano),
    ("softech.kg", "Ноутбуки", "https://softech.kg/noutbuki/", "page", _parse_softech),
    ("softech.kg", "Наушники", "https://softech.kg/naushniki/", "page", _parse_softech),
    ("kivano.kg", "Наушники", "https://www.kivano.kg/besprovodnye-naushniki-i-bluetooth-garnitury", "page", _parse_kivano),
    ("enter.kg", "Наушники", "https://enter.kg/naushniki_bishkek", "virtuemart", _parse_enter),
    ("myphone.kg", "Наушники", "https://www.myphone.kg/ru/catalog/audio", "page", _parse_myphone),
]


@dataclass
class _CacheEntry:
    expires_at: float
    rows: list[dict]


class SiteLiveMarketTracker(LiveMarketTracker):
    """Queries live Bishkek electronics sites in real time with short TTL caching."""

    def __init__(self, ttl_seconds: float = 300.0, timeout: float = 4.5, fetch_fn=_fetch):
        self.ttl_seconds = ttl_seconds
        self.timeout = timeout
        self.fetch_fn = fetch_fn
        self._cache: dict[tuple[str, str, str], _CacheEntry] = {}
        self._lock = threading.Lock()

    def search(self, category: str, brand: str, title: str, limit: int = 8) -> list[dict]:
        query = (title or brand or "").strip()
        if not query:
            return []
        key = (category, brand.casefold().strip(), query.casefold())
        now = time.monotonic()
        with self._lock:
            entry = self._cache.get(key)
            if entry is not None and entry.expires_at > now:
                return list(entry.rows[:limit])

        q_enc = quote_plus(query[:80])
        search_targets = [
            (f"https://www.myphone.kg/ru/catalog/search?q={q_enc}", _parse_myphone),
            (f"https://softech.kg/index.php?route=product/search&search={q_enc}", _parse_softech),
            (f"https://enter.kg/search?keyword={q_enc}", _parse_enter),
        ]

        def _run(target):
            url, parser = target
            try:
                page = self.fetch_fn(url, self.timeout)
                return parser(page, category, url)
            except Exception:
                return []

        rows: list[dict] = []
        seen_urls: set[str] = set()
        with ThreadPoolExecutor(max_workers=3) as pool:
            for site_rows in pool.map(_run, search_targets):
                for r in site_rows:
                    if r["source_url"] in seen_urls:
                        continue
                    if brand and r["brand"].casefold() != brand.casefold():
                        continue
                    seen_urls.add(r["source_url"])
                    rows.append(r)

        # Prefer one from each host so results span all answering sites.
        ordered: list[dict] = []
        seen_hosts: set[str] = set()
        for r in rows:
            host = urlsplit(r["source_url"]).netloc.removeprefix("www.").casefold()
            if host not in seen_hosts:
                seen_hosts.add(host)
                ordered.append(r)
        for r in rows:
            if r not in ordered:
                ordered.append(r)

        with self._lock:
            self._cache[key] = _CacheEntry(now + self.ttl_seconds, ordered)
        return ordered[:limit]

    def sync_catalog(self, delay: float = 0.35, max_pages: int = 50) -> list[dict]:
        """Collect all currently listed catalog rows across all pages without a fixed limit."""
        seen: set[str] = set()
        collected: list[dict] = []
        blocked: set[str] = set()
        for _, category, base_url, style, parser in CATALOG_SOURCES:
            host = urlsplit(base_url).netloc
            if host in blocked:
                continue
            for page in range(1, max_pages + 1):
                if style == "page":
                    sep = "&" if "?" in base_url else "?"
                    url = base_url if page == 1 else f"{base_url}{sep}page={page}"
                else:
                    start = (page - 1) * 100 + 1
                    url = base_url if page == 1 else f"{base_url}/results,{start}-100"
                if page > 1 and delay > 0:
                    time.sleep(delay)
                try:
                    page_html = self.fetch_fn(url, max(self.timeout, 10.0))
                except _Blocked:
                    blocked.add(host)
                    break
                except Exception:
                    break
                added = 0
                for row in parser(page_html, category, url):
                    if row["source_url"] in seen:
                        continue
                    seen.add(row["source_url"])
                    collected.append(row)
                    added += 1
                if added == 0:
                    break
        return collected
