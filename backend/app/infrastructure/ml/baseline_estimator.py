import csv
from os import PathLike
import re
from collections import defaultdict
from statistics import quantiles, median
from app.application.ports import PriceEstimator, EstimateUnavailable
from app.domain.value_objects import PriceEstimate


CONDITION_FACTOR = {
    "new": 1.25,
    "like_new": 1.12,
    "used": 1.00,
    "broken": 0.30,
}
FALLBACK_CONDITIONS = ("new", "like_new", "used", "broken")


def normalize(text):
    text = (
        text.casefold()
        .replace("айфон", "iphone")
        .replace("про", "pro")
        .replace("макс", "max")
    )
    return " ".join(re.findall(r"[a-zа-яё]+|\d+", text))


def capacity(text):
    match = re.search(r"\b(1|64|128|256|512|1024)\s*(tb|тб|gb|гб)?\b", text.casefold())
    if not match:
        return None
    size, unit = match.groups()
    if size == "1":
        return "1024" if unit in ("tb", "тб") else None
    return size


def read_csv(path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


class BaselineEstimator(PriceEstimator):
    """Medians by group. `data` is a CSV path or rows (dicts) from MarketDataRepository."""

    def __init__(self, data):
        rows = read_csv(data) if isinstance(data, (str, PathLike)) else data
        groups = defaultdict(list)
        self.catalog = defaultdict(dict)
        for row in rows:
            category, brand, condition = (
                row["category"],
                row["brand"].casefold(),
                row["condition"],
            )
            model, storage = row.get("model") or "", row.get("storage_gb") or ""
            price = int(row["price"])
            if price <= 0:
                raise ValueError("Expected positive prices")
            self.catalog[category, brand].setdefault(model, [])
            sizes = self.catalog[category, brand][model]
            if storage not in sizes:
                sizes.append(storage)
            groups[category, condition].append(price)
            groups[category, condition, brand].append(price)
            groups[category, condition, brand, model, storage].append(price)
        if not groups:
            raise ValueError("Empty dataset")
        self.summaries = {key: self._summary(values) for key, values in groups.items()}

    @staticmethod
    def _summary(values):
        low, _, high = (
            quantiles(values, n=4, method="inclusive")
            if len(values) > 1
            else values * 3
        )
        n = len(values)
        return PriceEstimate(
            int(median(values)),
            int(low),
            int(high),
            n,
            "high" if n >= 50 else "medium" if n >= 10 else "low",
        )

    def resolve(self, category, brand, condition, title, description):
        brand = brand.strip().casefold()
        models = self.catalog.get((category, brand), {})
        for text in (title, description):
            normalized = " " + normalize(text) + " "
            for model in sorted(models, key=len, reverse=True):
                name = normalize(model)
                aliases = [name]
                if name.startswith(("iphone ", "galaxy ")):
                    aliases.append(name.split(" ", 1)[1])
                if any(f" {alias} " in normalized for alias in aliases):
                    sizes = models[model]
                    size = capacity(title) or capacity(description)
                    if size not in sizes:
                        size = sizes[0]
                    key = (category, condition, brand, model, size)
                    if key in self.summaries:
                        return key
        key = (category, condition, brand)
        if key in self.summaries:
            return key
        if key[:2] in self.summaries:
            return key[:2]
        raise EstimateUnavailable(category)

    def estimate(self, category, brand, condition, title="", description=""):
        try:
            return self.summaries[
                self.resolve(category, brand, condition, title, description)
            ]
        except EstimateUnavailable:
            target_factor = CONDITION_FACTOR.get(condition)
            if target_factor is None:
                raise
            for fallback in FALLBACK_CONDITIONS:
                if fallback == condition:
                    continue
                try:
                    base = self.summaries[
                        self.resolve(category, brand, fallback, title, description)
                    ]
                except EstimateUnavailable:
                    continue
                ratio = target_factor / CONDITION_FACTOR[fallback]
                scale = lambda v: max(1, round((v * ratio) / 10) * 10)
                return PriceEstimate(
                    market_price=scale(base.market_price),
                    range_min=scale(base.range_min),
                    range_max=scale(base.range_max),
                    sample_size=base.sample_size,
                    confidence=base.confidence,
                )
            raise
