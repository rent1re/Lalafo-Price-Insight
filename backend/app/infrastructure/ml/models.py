"""Which catalog model a listing is about: shared by the estimator and similar listings."""

import re
from collections import defaultdict

# Russian spellings sellers use for model words; replaced word by word, never inside words
# («продаю» must stay «продаю», not become «proдаю»).
WORDS = {
    "айфон": "iphone", "айфона": "iphone", "про": "pro", "макс": "max", "плюс": "plus",
    "мини": "mini", "ультра": "ultra", "галакси": "galaxy", "поко": "poco", "редми": "redmi",
    "аирподс": "airpods", "эирподс": "airpods", "макбук": "macbook", "эйр": "air",
    "айпад": "ipad", "ps": "playstation", "пс": "playstation", "плейстейшн": "playstation",
    "плейстейшен": "playstation", "иксбокс": "xbox", "нинтендо": "nintendo", "вотч": "watch",
    "часы": "watch",
}
# Sub-brands and spellings sellers pick in the brand field; the data files the parent brand.
BRANDS = {
    "poco": "xiaomi", "redmi": "xiaomi", "mi": "xiaomi", "сяоми": "xiaomi", "ксиоми": "xiaomi",
    "iphone": "apple", "айфон": "apple", "эпл": "apple", "самсунг": "samsung",
}
# Prefixes sellers drop: «14 Pro» for iPhone 14 Pro, «S24» for Galaxy S24, «X6 Pro» for POCO X6 Pro.
PREFIXES = ("iphone ", "galaxy ", "poco ", "apple ")
# Words sellers leave out of a model name: «Apple Watch 9» for Apple Watch Series 9.
OPTIONAL = (" series",)


def normalize(text: str) -> str:
    text = text.casefold().replace("ё", "е").replace("+", " plus ")
    return " ".join(WORDS.get(w, w) for w in re.findall(r"[a-zа-я]+|\d+", text))


def brand_key(brand: str) -> str:
    brand = brand.strip().casefold()
    return BRANDS.get(brand, brand)


def capacity(text: str) -> str | None:
    match = re.search(r"\b(1|64|128|256|512|1024)\s*(tb|тб|gb|гб)?\b", text.casefold())
    if not match:
        return None
    size, unit = match.groups()
    if size == "1":
        return "1024" if unit in ("tb", "тб") else None
    return size


class ModelIndex:
    """Models and storage sizes per (category, brand) seen in market rows."""

    def __init__(self, rows):
        self.catalog = defaultdict(dict)
        for row in rows:
            model = row.get("model") or ""
            if not model:
                continue
            sizes = self.catalog[row["category"], brand_key(row["brand"])].setdefault(model, [])
            storage = row.get("storage_gb") or ""
            if storage not in sizes:
                sizes.append(storage)

    def has_models(self, category) -> bool:
        return any(c == category and models for (c, _), models in self.catalog.items())

    def identify(self, category, brand, title, description="") -> tuple[str, str] | None:
        """(model, storage) named in the title, else in the description; None if neither names one.

        Longest names first, so «iPhone 14 Pro» is not read as «iPhone 14». A storage size the
        data does not have for the model falls back to the model's first size.
        """
        models = self.catalog.get((category, brand_key(brand)), {})
        for text in (title, description):
            normalized = f" {normalize(text)} "
            for model in sorted(models, key=len, reverse=True):
                name = normalize(model)
                aliases = [name]
                for word in OPTIONAL:
                    aliases += [a.replace(word, "") for a in aliases if word in a]
                aliases += [a.split(" ", 1)[1] for a in aliases if a.startswith(PREFIXES)]
                if any(f" {alias} " in normalized for alias in aliases):
                    sizes = models[model]
                    size = capacity(title) or capacity(description)
                    return model, size if size in sizes else sizes[0]
        return None
