"""Fill the feed with demo listings from a separate demo seller, through the public API.

    python scripts/seed_demo_listings.py --api-url http://localhost:8000 --dry-run
    python scripts/seed_demo_listings.py --api-url http://localhost:8000
    python scripts/seed_demo_listings.py --api-url http://localhost:8000 --delete-demo

Credentials come only from the environment, never from arguments or files in git:
DEMO_SELLER_EMAIL and DEMO_SELLER_PASSWORD (the account is registered on the first run),
or DEMO_SELLER_TOKEN (an access token of an existing demo seller).

- 5 listings in each of the 9 categories (45, under the 50 photos per account limit).
- Prices come from the market data of the repository: the service's own estimate
  (POST /api/estimate) times a spread factor, so the feed shows all three labels.
  Where the service has no data, the reference price is the median of the same model in
  ml/data/listings.csv, else the used price in ml/data/catalog.csv, and the app shows its
  own «нет данных» / «мало данных» state.
- Photos are neutral illustrations drawn here (no logos, trademarks or text), JPEG up to
  800 px and about 100 KB, uploaded with POST /api/photos like any user photo.
- Idempotent: a listing with the same title by the demo seller is skipped.
- --delete-demo deletes only the listings of the account whose name is «Демо продавец».
- Demo listings are ordinary user listings (source=user): the estimator never learns from them.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import math
import os
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path

DEMO_SELLER_NAME = "Демо продавец"
DEMO_CITY = "Бишкек"
DEMO_ABOUT = "Демонстрационные объявления для показа прототипа Lalafo Price Insight."
ML_DATA = Path(__file__).resolve().parents[2] / "ml" / "data"
MAX_WIDTH = 800
MAX_PHOTO_BYTES = 100_000


@dataclass(frozen=True)
class DemoItem:
    category: str
    brand: str
    model: str  # for the reference price and the picture; the service reads it from the title
    storage: str
    condition: str
    title: str
    description: str
    factor: float  # price = estimate x factor: < 0.85 below market, > 1.15 above market
    shape: str  # what the illustration draws


def _i(category, brand, model, storage, condition, title, description, factor, shape):
    return DemoItem(category, brand, model, storage, condition, title, description, factor, shape)


PICKUP = "Бишкек, самовывоз или доставка по городу."

ITEMS: tuple[DemoItem, ...] = (
    # Смартфоны: the real sample has 7-13 listings per model, so these are normal estimates.
    _i("Смартфоны", "Apple", "iPhone 14", "128", "used", "iPhone 14 128 ГБ, синий, Б/у",
       f"Аккумулятор 86%, Face ID работает, экран без царапин. Коробка и кабель. {PICKUP}",
       0.8, "phone"),
    _i("Смартфоны", "Apple", "iPhone 15 Pro", "256", "used",
       "iPhone 15 Pro 256 ГБ, натуральный титан, Б/у",
       f"Носил в чехле, на стекле защитная плёнка. АКБ 91%, не вскрывался. {PICKUP}",
       1.0, "phone"),
    _i("Смартфоны", "Samsung", "Galaxy S24 Ultra", "256", "used",
       "Samsung Galaxy S24 Ultra 256 ГБ, чёрный, Б/у",
       f"Полный комплект, стилус на месте. Мелкие потёртости на рамке. {PICKUP}",
       1.25, "phone"),
    _i("Смартфоны", "Xiaomi", "Redmi Note 13", "256", "used",
       "Xiaomi Redmi Note 13 256 ГБ, зелёный, Б/у",
       f"Две сим-карты, батарея держит день. В подарок чехол и стекло. {PICKUP}",
       0.97, "phone"),
    _i("Смартфоны", "Apple", "iPhone 13", "128", "used", "iPhone 13 128 ГБ, белый, Б/у",
       f"Состояние хорошее, всё работает. Аккумулятор 84%. Только телефон и кабель. {PICKUP}",
       1.04, "phone"),
    # Ноутбуки: few real listings; exact models fall back to demo data, as the app says.
    _i("Ноутбуки", "Asus", "VivoBook 15", "512", "used", "Asus VivoBook 15, 512 ГБ SSD, Б/у",
       f"Для учёбы и офиса: 8 ГБ ОЗУ, Windows 11, батарея держит 4 часа. {PICKUP}",
       1.25, "laptop"),
    _i("Ноутбуки", "Apple", "MacBook Air M1", "256", "used",
       "MacBook Air M1 8/256 ГБ, серый космос, Б/у",
       f"Циклов зарядки 180, клавиатура и экран без дефектов. Родная зарядка. {PICKUP}",
       1.0, "laptop"),
    _i("Ноутбуки", "Lenovo", "Legion 5", "512", "used",
       "Lenovo Legion 5 Ryzen 7, RTX 3060, 512 ГБ, Б/у",
       f"Игровой ноутбук, 16 ГБ ОЗУ, экран 165 Гц. Чистили и меняли термопасту. {PICKUP}",
       0.8, "laptop"),
    _i("Ноутбуки", "Apple", "MacBook Air M2", "256", "used",
       "MacBook Air M2 256 ГБ, полночь, Б/у",
       f"Куплен в прошлом году, циклов 95. В комплекте коробка и зарядка. {PICKUP}",
       1.0, "laptop"),
    _i("Ноутбуки", "Lenovo", "ThinkPad T480", "256", "used",
       "Lenovo ThinkPad T480, Core i5, 256 ГБ, Б/у",
       f"Надёжный рабочий ноутбук, 16 ГБ ОЗУ, две батареи. Следы использования. {PICKUP}",
       0.95, "laptop"),
    # Наушники
    _i("Наушники", "Sony", "WH-1000XM4", "", "used", "Sony WH-1000XM4, синие, Б/у",
       f"Лёгкие потёртости на оголовье, звук без нареканий. Родной кейс. {PICKUP}",
       1.25, "headphones"),
    _i("Наушники", "Apple", "AirPods Max", "", "used", "AirPods Max, серебристые, Б/у",
       f"Оригинал, серийный номер проверяется. Амбушюры чистые, есть чехол Smart Case. {PICKUP}",
       1.0, "headphones"),
    _i("Наушники", "Sony", "WH-1000XM5", "", "used", "Sony WH-1000XM5, чёрные, Б/у",
       f"Шумоподавление работает отлично, заряд держит 25+ часов. Кейс и кабель. {PICKUP}",
       0.8, "headphones"),
    _i("Наушники", "Apple", "AirPods Pro 2", "", "used", "AirPods Pro 2, Б/у, оригинал",
       f"Покупал в официальном магазине, чек есть. Оба наушника и кейс заряжаются. {PICKUP}",
       1.0, "earbuds"),
    _i("Наушники", "JBL", "Tune 720BT", "", "new", "JBL Tune 720BT, новые, в упаковке",
       f"Не распечатаны, подарок не подошёл по цвету. Беспроводные, до 76 часов. {PICKUP}",
       1.0, "headphones"),
    # Планшеты: 3-5 real listings per group at most; the rest has no data.
    _i("Планшеты", "Apple", "iPad 10", "256", "used", "iPad 10 256 ГБ Wi-Fi, голубой, Б/у",
       f"Экран без царапин, всегда в чехле. Подходит для рисования со стилусом. {PICKUP}",
       0.8, "tablet"),
    _i("Планшеты", "Apple", "iPad 9", "64", "used", "iPad 9 64 ГБ Wi-Fi, серый, Б/у",
       f"Для ребёнка или учёбы, аккумулятор держит хорошо. Зарядка в комплекте. {PICKUP}",
       1.0, "tablet"),
    _i("Планшеты", "Apple", "iPad 10", "64", "used", "iPad 10 64 ГБ Wi-Fi, серебристый, Б/у",
       f"Небольшая потёртость на углу корпуса, экран идеальный. {PICKUP}",
       1.25, "tablet"),
    _i("Планшеты", "Xiaomi", "Xiaomi Pad 6", "128", "used", "Xiaomi Pad 6 8/128 ГБ, Б/у",
       f"Экран 144 Гц, четыре динамика. В комплекте чехол-книжка. {PICKUP}",
       1.0, "tablet"),
    _i("Планшеты", "Samsung", "Galaxy Tab S9", "128", "used",
       "Samsung Galaxy Tab S9 128 ГБ, графит, Б/у",
       f"Стилус S Pen в комплекте, защитное стекло с первого дня. {PICKUP}",
       1.0, "tablet"),
    # Смарт-часы
    _i("Смарт-часы", "Apple", "Apple Watch SE", "", "like_new",
       "Apple Watch SE 44 мм, как новые",
       f"Носил пару месяцев, аккумулятор 99%. Два ремешка и зарядка. {PICKUP}",
       1.0, "watch"),
    _i("Смарт-часы", "Apple", "Apple Watch Series 8", "", "like_new",
       "Apple Watch Series 8 45 мм, как новые",
       f"Без царапин, стекло под плёнкой. Полный комплект в коробке. {PICKUP}",
       1.0, "watch"),
    _i("Смарт-часы", "Apple", "Apple Watch Ultra 2", "", "like_new",
       "Apple Watch Ultra 2 49 мм, титан, как новые",
       f"Почти не носил, есть оранжевый ремешок Alpine. Коробка и чек. {PICKUP}",
       1.0, "watch"),
    _i("Смарт-часы", "Samsung", "Galaxy Watch 6", "", "used", "Samsung Galaxy Watch 6 44 мм, Б/у",
       f"Пульс, сон и ЭКГ работают, держат заряд два дня. Зарядка есть. {PICKUP}",
       1.0, "watch"),
    _i("Смарт-часы", "Apple", "Apple Watch SE 2", "", "used", "Apple Watch SE 2 40 мм, Б/у",
       f"Мелкие следы на корпусе, экран целый. Спортивный ремешок. {PICKUP}",
       1.0, "watch"),
    # Игровые приставки
    _i("Игровые приставки", "Sony", "PlayStation 5", "", "new",
       "PlayStation 5 с дисководом, новая, запечатанная",
       f"Новая приставка, гарантия магазина. Один геймпад в комплекте. {PICKUP}",
       1.0, "console"),
    _i("Игровые приставки", "Sony", "PlayStation 5", "", "new",
       "PlayStation 5 Slim, новая, два геймпада",
       f"Не распакована, второй геймпад докупил отдельно. Срочно. {PICKUP}",
       0.8, "console"),
    _i("Игровые приставки", "Nintendo", "Nintendo Switch OLED", "", "new",
       "Nintendo Switch OLED, новая, белая",
       f"В упаковке, подарок. Можно проверить при встрече. {PICKUP}",
       1.0, "console"),
    _i("Игровые приставки", "Sony", "PlayStation 4", "", "used", "PlayStation 4 500 ГБ, Б/у",
       f"Работает тихо, чистили от пыли. Геймпад и три игры на дисках. {PICKUP}",
       1.0, "console"),
    _i("Игровые приставки", "Microsoft", "Xbox Series S", "", "new",
       "Xbox Series S 512 ГБ, новая",
       f"Запечатанная коробка, геймпад в комплекте. {PICKUP}",
       1.0, "console"),
    # Шины, велосипеды, коляски: the service prices them by brand and condition only.
    _i("Шины", "Continental", "", "", "used", "Шины 225/65 R17, зима, Continental, Б/у, комплект",
       "Комплект 4 шт, протектор 6 мм, без грыж и порезов. Бишкек, самовывоз.",
       0.8, "tyre"),
    _i("Шины", "Hankook", "", "", "used", "Шины 205/55 R16, лето, Hankook, Б/у, комплект",
       "4 шт, откатали один сезон, остаток протектора 7 мм. Бишкек, самовывоз.",
       1.0, "tyre"),
    _i("Шины", "Michelin", "", "", "used", "Шины 235/55 R18, всесезонные, Michelin, Б/у",
       "Комплект 4 шт, износ равномерный, без ремонтов. Бишкек, самовывоз.",
       1.25, "tyre"),
    _i("Шины", "Nokian", "", "", "used", "Шины 215/60 R16, зима, Nokian, Б/у, комплект",
       "Шипы на месте, хранились в помещении. 4 шт. Бишкек, самовывоз.",
       1.0, "tyre"),
    _i("Шины", "Bridgestone", "", "", "used", "Шины 195/65 R15, лето, Bridgestone, Б/у",
       "Комплект 4 шт, протектор 5 мм. Подойдут на седан. Бишкек, самовывоз.",
       0.95, "tyre"),
    _i("Велосипеды", "Giant", "", "", "used", "Горный велосипед Giant, рама M, Б/у",
       f"Колёса 27,5, гидравлические тормоза, обслужен этой весной. {PICKUP}",
       1.0, "bicycle"),
    _i("Велосипеды", "Forward", "", "", "used", "Городской велосипед Forward, рама L, Б/у",
       f"Крылья, багажник, 7 скоростей. Подходит для поездок по городу. {PICKUP}",
       0.8, "bicycle"),
    _i("Велосипеды", "Merida", "", "", "used", "Горный велосипед Merida, рама S, Б/у",
       f"Алюминиевая рама, вилка с блокировкой. Новая цепь. {PICKUP}",
       1.25, "bicycle"),
    _i("Велосипеды", "Stels", "", "", "used", "Подростковый велосипед Stels, колёса 24, Б/у",
       f"Для ребёнка 9–13 лет, всё исправно, накачан. {PICKUP}",
       1.0, "bicycle"),
    _i("Велосипеды", "Trek", "", "", "used", "Велосипед Trek, рама M, Б/у",
       f"Лёгкий и надёжный, 21 скорость. Небольшие сколы краски. {PICKUP}",
       1.0, "bicycle"),
    _i("Детские коляски", "Cybex", "", "", "used", "Коляска Cybex, прогулочная, Б/у",
       f"Складывается одной рукой, дождевик в комплекте. Без пятен. {PICKUP}",
       1.0, "stroller"),
    _i("Детские коляски", "Anex", "", "", "used", "Коляска Anex 2 в 1, Б/у",
       f"Люлька и прогулочный блок, сумка для мамы. Колёса без люфта. {PICKUP}",
       0.8, "stroller"),
    _i("Детские коляски", "Joie", "", "", "used", "Коляска Joie, прогулочная, Б/у",
       f"Лёгкая, удобная для поездок. Капюшон и корзина целые. {PICKUP}",
       1.25, "stroller"),
    _i("Детские коляски", "Chicco", "", "", "used", "Коляска-трость Chicco, Б/у",
       f"Компактная, для путешествий. Следы использования на ручках. {PICKUP}",
       1.0, "stroller"),
    _i("Детские коляски", "Babyzen", "", "", "used", "Коляска Babyzen YOYO, Б/у",
       f"Проходит как ручная кладь в самолёт. Чехлы постираны. {PICKUP}",
       1.0, "stroller"),
)


# --- prices -----------------------------------------------------------------------------

def _rows(name: str) -> list[dict]:
    path = ML_DATA / name
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def reference_price(item: DemoItem, listings: list[dict], catalog: list[dict]) -> int:
    """A price for a group the service cannot estimate, from the repository's market data:
    the median of the same model (or brand, for categories without models) in the real
    sample, else the used price of the model in the catalog, else the category median."""
    def same(row, keys):
        return all(row.get(k, "") == v for k, v in keys.items())

    keys = {"category": item.category, "brand": item.brand}
    if item.model:
        keys["model"] = item.model
    for rows, column in ((listings, "price"), (catalog, "used")):
        prices = [int(float(r[column])) for r in rows if same(r, keys) and r.get(column)]
        if prices:
            return int(statistics.median(prices))
    prices = [int(float(r["price"])) for r in listings if r["category"] == item.category]
    if not prices:
        raise ValueError(f"Нет рыночных данных для {item.category}")
    return int(statistics.median(prices))


def round_price(value: float) -> int:
    step = 100 if value < 20_000 else 500
    return max(step, int(round(value / step)) * step)


# --- photos -----------------------------------------------------------------------------

PALETTE = [
    (52, 73, 94), (39, 110, 155), (192, 57, 43), (39, 130, 96), (142, 68, 173),
    (211, 84, 0), (44, 62, 80), (22, 160, 133), (127, 140, 141), (176, 58, 46),
]


def _seed(item: DemoItem) -> int:
    return int.from_bytes(hashlib.sha256(item.title.encode()).digest()[:4], "big")


def render_photo(item: DemoItem) -> bytes:
    """A neutral illustration of the item: its silhouette, colour by title, no text or logos."""
    from PIL import Image, ImageDraw, ImageFilter

    scale, w, h = 2, MAX_WIDTH, 600
    W, H = w * scale, h * scale
    seed = _seed(item)
    color = PALETTE[seed % len(PALETTE)]
    light = tuple(min(255, c + 150) for c in color)
    back_top = tuple(240 - (seed >> (i * 3)) % 18 for i in range(3))
    back_bottom = tuple(max(200, c - 22) for c in back_top)

    img = Image.new("RGB", (W, H), back_top)
    d = ImageDraw.Draw(img)
    for y in range(H):  # soft vertical gradient, like a studio backdrop
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(back_top, back_bottom)))

    shadow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(shadow).ellipse([W * 0.25, H * 0.82, W * 0.75, H * 0.9], fill=90)
    shadow = shadow.filter(ImageFilter.GaussianBlur(30))
    img.paste((0, 0, 0), mask=shadow)

    d = ImageDraw.Draw(img)
    cx, cy = W / 2, H * 0.5
    dark = tuple(max(0, c - 40) for c in color)
    screen = (28, 32, 40)
    glass = tuple(min(255, c + 60) for c in color)
    S = H / 600  # unit: one pixel of a 600 px tall picture

    def rr(box, r, **kw):
        d.rounded_rectangle([round(v) for v in box], radius=round(r), **kw)

    shape = item.shape
    if shape == "phone":
        pw, ph = 190 * S, 380 * S
        rr([cx - pw / 2, cy - ph / 2, cx + pw / 2, cy + ph / 2], 34 * S, fill=dark)
        rr([cx - pw / 2 + 10 * S, cy - ph / 2 + 10 * S, cx + pw / 2 - 10 * S, cy + ph / 2 - 10 * S],
           26 * S, fill=screen)
        rr([cx - pw / 2 + 18 * S, cy - ph / 2 + 50 * S, cx + pw / 2 - 18 * S, cy + 40 * S], 14 * S, fill=glass)
        rr([cx - 34 * S, cy - ph / 2 + 20 * S, cx + 34 * S, cy - ph / 2 + 36 * S], 8 * S, fill=(0, 0, 0))
        for i in range(3):
            rr([cx - pw / 2 + 18 * S, cy + 60 * S + i * 34 * S, cx + pw / 2 - 18 * S - i * 30 * S,
                cy + 80 * S + i * 34 * S], 8 * S, fill=(70, 76, 88))
    elif shape == "laptop":
        lw, lh = 420 * S, 260 * S
        top = cy - 170 * S
        rr([cx - lw / 2, top, cx + lw / 2, top + lh], 16 * S, fill=dark)
        rr([cx - lw / 2 + 14 * S, top + 14 * S, cx + lw / 2 - 14 * S, top + lh - 12 * S], 8 * S, fill=screen)
        rr([cx - lw / 2 + 40 * S, top + 50 * S, cx + 40 * S, top + 140 * S], 10 * S, fill=glass)
        rr([cx + 60 * S, top + 50 * S, cx + lw / 2 - 40 * S, top + 200 * S], 10 * S, fill=(70, 76, 88))
        base = top + lh
        d.polygon([(cx - lw / 2 - 40 * S, base + 40 * S), (cx + lw / 2 + 40 * S, base + 40 * S),
                   (cx + lw / 2, base), (cx - lw / 2, base)], fill=(206, 209, 215))
        rr([cx - 60 * S, base + 30 * S, cx + 60 * S, base + 40 * S], 4 * S, fill=(176, 179, 186))
    elif shape == "headphones":
        r = 150 * S
        d.arc([cx - r, cy - r - 40 * S, cx + r, cy + r - 40 * S], 180, 360, fill=dark, width=round(26 * S))
        for side in (-1, 1):
            x = cx + side * r
            rr([x - 50 * S, cy - 50 * S, x + 50 * S, cy + 110 * S], 44 * S, fill=dark)
            rr([x - 34 * S - side * 14 * S, cy - 34 * S, x + 34 * S - side * 14 * S, cy + 94 * S],
               32 * S, fill=light)
    elif shape == "earbuds":
        rr([cx - 120 * S, cy - 60 * S, cx + 120 * S, cy + 130 * S], 70 * S, fill=(245, 245, 245),
           outline=(200, 200, 205), width=round(4 * S))
        d.line([(cx - 118 * S, cy + 10 * S), (cx + 118 * S, cy + 10 * S)], fill=(205, 205, 210), width=round(4 * S))
        d.ellipse([cx - 8 * S, cy + 40 * S, cx + 8 * S, cy + 56 * S], fill=color)
        for side in (-1, 1):
            x = cx + side * 60 * S
            d.ellipse([x - 32 * S, cy - 170 * S, x + 32 * S, cy - 110 * S], fill=(250, 250, 250),
                      outline=(200, 200, 205), width=round(3 * S))
            rr([x - 12 * S, cy - 130 * S, x + 12 * S, cy - 60 * S], 12 * S, fill=(250, 250, 250),
               outline=(200, 200, 205), width=round(3 * S))
    elif shape == "tablet":
        tw, th = 400 * S, 300 * S
        rr([cx - tw / 2, cy - th / 2, cx + tw / 2, cy + th / 2], 30 * S, fill=dark)
        rr([cx - tw / 2 + 16 * S, cy - th / 2 + 16 * S, cx + tw / 2 - 16 * S, cy + th / 2 - 16 * S],
           18 * S, fill=screen)
        for i in range(3):
            for j in range(2):
                x0 = cx - tw / 2 + 40 * S + i * 115 * S
                y0 = cy - th / 2 + 40 * S + j * 115 * S
                rr([x0, y0, x0 + 95 * S, y0 + 95 * S], 18 * S, fill=glass if (i + j) % 2 else (70, 76, 88))
    elif shape == "watch":
        d.rectangle([cx - 60 * S, cy - 240 * S, cx + 60 * S, cy + 240 * S], fill=light)
        rr([cx - 110 * S, cy - 130 * S, cx + 110 * S, cy + 130 * S], 50 * S, fill=dark)
        rr([cx - 92 * S, cy - 112 * S, cx + 92 * S, cy + 112 * S], 40 * S, fill=screen)
        d.arc([cx - 60 * S, cy - 60 * S, cx + 60 * S, cy + 60 * S], -90, 160, fill=glass, width=round(14 * S))
        rr([cx + 108 * S, cy - 40 * S, cx + 124 * S, cy + 10 * S], 6 * S, fill=dark)
    elif shape == "console":
        rr([cx - 230 * S, cy - 150 * S, cx + 30 * S, cy + 150 * S], 24 * S, fill=(245, 245, 247),
           outline=(210, 210, 215), width=round(4 * S))
        rr([cx - 120 * S, cy - 150 * S, cx - 80 * S, cy + 150 * S], 8 * S, fill=dark)
        gx, gy = cx + 150 * S, cy + 70 * S
        rr([gx - 110 * S, gy - 55 * S, gx + 110 * S, gy + 40 * S], 45 * S, fill=dark)
        d.ellipse([gx - 140 * S, gy - 30 * S, gx - 50 * S, gy + 90 * S], fill=dark)
        d.ellipse([gx + 50 * S, gy - 30 * S, gx + 140 * S, gy + 90 * S], fill=dark)
        for dx in (-60, 60):
            d.ellipse([gx + dx * S - 16 * S, gy - 16 * S, gx + dx * S + 16 * S, gy + 16 * S], fill=light)
    elif shape == "tyre":
        for k, dx in enumerate((-110, 110)):
            x, r = cx + dx * S, 190 * S
            d.ellipse([x - r, cy - r, x + r, cy + r], fill=(38, 38, 42))
            n = 28
            for i in range(n):  # tread blocks
                a = 2 * math.pi * i / n + k * 0.1
                x0, y0 = x + math.cos(a) * (r - 12 * S), cy + math.sin(a) * (r - 12 * S)
                d.ellipse([x0 - 9 * S, y0 - 9 * S, x0 + 9 * S, y0 + 9 * S], fill=(62, 62, 68))
            d.ellipse([x - r * 0.58, cy - r * 0.58, x + r * 0.58, cy + r * 0.58], fill=(170, 172, 178))
            d.ellipse([x - r * 0.45, cy - r * 0.45, x + r * 0.45, cy + r * 0.45], fill=(212, 214, 220))
            d.ellipse([x - r * 0.12, cy - r * 0.12, x + r * 0.12, cy + r * 0.12], fill=(120, 124, 132))
    elif shape == "bicycle":
        r, y = 120 * S, cy + 80 * S
        back, front = (cx - 170 * S, y), (cx + 170 * S, y)
        for x, yy in (back, front):
            d.ellipse([x - r, yy - r, x + r, yy + r], outline=(40, 40, 44), width=round(14 * S))
            d.ellipse([x - 10 * S, yy - 10 * S, x + 10 * S, yy + 10 * S], fill=(90, 90, 96))
        pedal = (cx - 20 * S, y)
        seat = (cx - 70 * S, y - 170 * S)
        head = (cx + 110 * S, y - 170 * S)
        width = round(16 * S)
        for a, b in ((back, pedal), (pedal, seat), (seat, back), (seat, head), (pedal, head), (head, front)):
            d.line([a, b], fill=color, width=width)
        rr([seat[0] - 45 * S, seat[1] - 22 * S, seat[0] + 35 * S, seat[1] - 6 * S], 8 * S, fill=(30, 30, 34))
        d.line([head, (head[0] - 10 * S, head[1] - 50 * S)], fill=dark, width=width)
        d.line([(head[0] - 50 * S, head[1] - 55 * S), (head[0] + 30 * S, head[1] - 50 * S)],
               fill=(30, 30, 34), width=width)
    else:  # stroller
        cy -= 50 * S
        d.pieslice([cx - 190 * S, cy - 230 * S, cx + 150 * S, cy + 110 * S], 180, 360, fill=dark)
        rr([cx - 190 * S, cy - 70 * S, cx + 150 * S, cy + 60 * S], 40 * S, fill=color)
        d.line([(cx + 150 * S, cy - 40 * S), (cx + 230 * S, cy - 200 * S)], fill=(50, 50, 55), width=round(14 * S))
        d.line([(cx + 205 * S, cy - 205 * S), (cx + 255 * S, cy - 195 * S)], fill=(30, 30, 34), width=round(18 * S))
        d.line([(cx - 130 * S, cy + 60 * S), (cx - 150 * S, cy + 160 * S)], fill=(50, 50, 55), width=round(10 * S))
        d.line([(cx + 100 * S, cy + 60 * S), (cx + 120 * S, cy + 160 * S)], fill=(50, 50, 55), width=round(10 * S))
        for x in (cx - 150 * S, cx + 120 * S):
            d.ellipse([x - 50 * S, cy + 110 * S, x + 50 * S, cy + 210 * S], outline=(40, 40, 44),
                      width=round(14 * S))

    img = img.resize((w, h), Image.LANCZOS)
    for quality in (85, 75, 65, 55, 45):
        out = io.BytesIO()
        img.save(out, "JPEG", quality=quality, optimize=True, progressive=True)
        if out.tell() <= MAX_PHOTO_BYTES:
            break
    return out.getvalue()


# --- API --------------------------------------------------------------------------------

class SeedError(Exception):
    pass


class Api:
    """The public API through any httpx-like client (httpx.Client or FastAPI's TestClient)."""

    def __init__(self, client, token: str = ""):
        self.client, self.token = client, token

    def _headers(self):
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    def _check(self, response, *ok):
        if response.status_code not in ok:
            raise SeedError(f"{response.request.method} {response.request.url.path}: "
                            f"{response.status_code} {response.text[:300]}")
        return response

    def estimate(self, item: DemoItem, price: int | None = None) -> dict | None:
        body = dict(category=item.category, brand=item.brand, condition=item.condition,
                    title=item.title, description=item.description)
        if price is not None:
            body["price"] = price
        r = self._check(self.client.post("/api/estimate", json=body), 200, 503)
        return r.json() if r.status_code == 200 else None

    def login(self, email: str, password: str) -> bool:
        r = self.client.post("/api/auth/login", json=dict(email=email, password=password))
        if r.status_code == 401:
            return False
        self.token = self._check(r, 200).json()["access_token"]
        return True

    def register(self, email: str, password: str) -> None:
        body = dict(email=email, password=password, display_name=DEMO_SELLER_NAME)
        self._check(self.client.post("/api/auth/register", json=body), 201)

    def me(self) -> dict:
        return self._check(self.client.get("/api/users/me", headers=self._headers()), 200).json()

    def update_profile(self, **fields) -> dict:
        r = self.client.patch("/api/users/me", json=fields, headers=self._headers())
        return self._check(r, 200).json()

    def listings_of(self, owner_id: str) -> list[dict]:
        out, offset = [], 0
        while True:
            r = self._check(self.client.get(
                "/api/listings", params=dict(owner_id=owner_id, limit=100, offset=offset)), 200)
            page = r.json()
            out += page
            if len(page) < 100:
                return out
            offset += 100

    def upload_photo(self, content: bytes) -> str:
        files = {"file": ("demo.jpg", content, "image/jpeg")}
        r = self.client.post("/api/photos", files=files, headers=self._headers())
        return self._check(r, 201).json()["photo_url"]

    def create(self, body: dict) -> dict:
        r = self.client.post("/api/listings", json=body, headers=self._headers())
        return self._check(r, 201).json()

    def delete(self, id: str) -> None:
        self._check(self.client.delete(f"/api/listings/{id}", headers=self._headers()), 204)


def sign_in(api: Api, env: dict, *, create: bool) -> dict | None:
    """The demo seller's profile, or None when it does not exist yet and create is False.

    Refuses an account with another name, so nobody seeds or deletes from a personal one.
    """
    if env.get("DEMO_SELLER_TOKEN"):
        api.token = env["DEMO_SELLER_TOKEN"]
    else:
        email, password = env.get("DEMO_SELLER_EMAIL"), env.get("DEMO_SELLER_PASSWORD")
        if not email or not password:
            raise SeedError("Задайте DEMO_SELLER_EMAIL и DEMO_SELLER_PASSWORD или DEMO_SELLER_TOKEN")
        if not api.login(email, password):
            if not create:
                return None
            api.register(email, password)
            if not api.login(email, password):
                raise SeedError("Не удалось войти после регистрации")
    me = api.me()
    if me["display_name"] != DEMO_SELLER_NAME:
        raise SeedError(f"Аккаунт называется «{me['display_name']}», а не «{DEMO_SELLER_NAME}»: "
                        "демо-объявления создаются и удаляются только от демо-продавца")
    return me


LABELS = {"below_market": "ниже рынка", "fair": "в рынке", "overpriced": "выше рынка", None: "нет данных"}


def plan(api: Api, item: DemoItem, listings: list[dict], catalog: list[dict]) -> tuple[int, str]:
    """The price for an item and how the app will mark it."""
    estimate = api.estimate(item)
    if estimate is None:
        return round_price(reference_price(item, listings, catalog)), "нет данных"
    price = round_price(estimate["market_price"] * item.factor)
    label = LABELS[api.estimate(item, price)["label"]]
    return price, f"{label}, оценка {estimate['market_price']}, {estimate['confidence']}"


def feed_order(items) -> list[DemoItem]:
    """Categories take turns, and the feed shows the newest first: created in reverse, its top
    reads smartphone, laptop, headphones... instead of five strollers in a row."""
    by_category: dict[str, list[DemoItem]] = {}
    for item in items:
        by_category.setdefault(item.category, []).append(item)
    rounds = max(len(group) for group in by_category.values())
    mixed = [g[i] for i in range(rounds) for g in by_category.values() if i < len(g)]
    return mixed[::-1]


def seed(api: Api, env: dict, *, dry_run: bool, out=print) -> dict:
    me = sign_in(api, env, create=not dry_run)
    existing = {l["title"] for l in api.listings_of(me["id"])} if me else set()
    if me is None:
        out(f"Аккаунта нет: будет зарегистрирован «{DEMO_SELLER_NAME}», {DEMO_CITY}")
    elif not dry_run and (me.get("city") != DEMO_CITY or not me.get("about")):
        api.update_profile(city=DEMO_CITY, about=DEMO_ABOUT)
    listings, catalog = _rows("listings.csv"), _rows("catalog.csv")
    created, skipped = [], []
    for item in feed_order(ITEMS):
        if item.title in existing:
            skipped.append(item.title)
            continue
        price, note = plan(api, item, listings, catalog)
        photo = render_photo(item)
        out(f"{'будет создано' if dry_run else 'создано'}: [{item.category}] {item.title} — "
            f"{price} сом ({note}), фото {len(photo) // 1024} КБ")
        if not dry_run:
            body = dict(category=item.category, brand=item.brand, condition=item.condition,
                        title=item.title, description=item.description, price=price,
                        photo_url=api.upload_photo(photo))
            api.create(body)
        created.append(item.title)
    out(f"Итого: {'будет создано' if dry_run else 'создано'} {len(created)}, "
        f"уже есть {len(skipped)}")
    return dict(created=created, skipped=skipped)


def delete_demo(api: Api, env: dict, *, dry_run: bool, out=print) -> list[str]:
    me = sign_in(api, env, create=False)
    if me is None:
        out("Демо-продавца нет: удалять нечего")
        return []
    titles = []
    for listing in api.listings_of(me["id"]):
        out(f"{'будет удалено' if dry_run else 'удалено'}: {listing['title']}")
        if not dry_run:
            api.delete(listing["id"])
        titles.append(listing["title"])
    out(f"Итого: {len(titles)}")
    return titles


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--api-url", required=True, help="адрес бэкенда, например http://localhost:8000")
    parser.add_argument("--dry-run", action="store_true", help="только показать, что будет сделано")
    parser.add_argument("--delete-demo", action="store_true", help="удалить объявления демо-продавца")
    args = parser.parse_args(argv)

    import httpx

    with httpx.Client(base_url=args.api_url.rstrip("/"), timeout=90) as client:
        api = Api(client)
        try:
            if args.delete_demo:
                delete_demo(api, dict(os.environ), dry_run=args.dry_run)
            else:
                seed(api, dict(os.environ), dry_run=args.dry_run)
        except SeedError as exc:
            print(f"Ошибка: {exc}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
