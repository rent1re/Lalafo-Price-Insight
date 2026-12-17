import csv
from os import PathLike
from collections import defaultdict
from dataclasses import replace
from statistics import quantiles, median
from app.application.ports import PriceEstimator, EstimateUnavailable
from app.domain.value_objects import PriceEstimate
from app.infrastructure.ml.models import ModelIndex, brand_key, capacity, normalize  # noqa: F401


def read_csv(path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


class BaselineEstimator(PriceEstimator):
    """Medians by group. `data` is a CSV path or rows (dicts) from MarketDataRepository."""

    def __init__(self, data):
        rows = read_csv(data) if isinstance(data, (str, PathLike)) else data
        groups = defaultdict(list)
        self.index = ModelIndex(rows)
        for row in rows:
            category, brand, condition = (
                row["category"],
                brand_key(row["brand"]),
                row["condition"],
            )
            model, storage = row.get("model") or "", row.get("storage_gb") or ""
            price = int(row["price"])
            if price <= 0:
                raise ValueError("Expected positive prices")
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
        brand = brand_key(brand)
        found = self.index.identify(category, brand, title, description)
        if found:
            key = (category, condition, brand, *found)
            if key in self.summaries:
                return key
        key = (category, condition, brand)
        if key in self.summaries:
            return key
        if key[:2] in self.summaries:
            return key[:2]
        raise EstimateUnavailable(category)

    def summary(self, key):
        """The estimate for a resolved key. A fallback to the whole brand or category mixes
        different models: however many listings it has, its price says little about this item,
        so its confidence is always low and it says what it matched."""
        found = self.summaries[key]
        if len(key) == 5:
            return found
        return replace(
            found, confidence="low", match="brand" if len(key) == 3 else "category"
        )

    def estimate(self, category, brand, condition, title="", description=""):
        return self.summary(
            self.resolve(category, brand, condition, title, description)
        )
