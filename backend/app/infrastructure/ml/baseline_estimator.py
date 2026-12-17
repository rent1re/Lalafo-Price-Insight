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


# Fewer listings than this in a group: no estimate at all («нет данных»).
MIN_SAMPLE = 3
# Fewer than this: an estimate marked «мало данных, оценка приблизительная» (confidence low).
FEW = 5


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
            "high" if n >= 50 else "medium" if n >= FEW else "low",
        )

    def _enough(self, key) -> bool:
        found = self.summaries.get(key)
        return found is not None and found.sample_size >= MIN_SAMPLE

    def resolve(self, category, brand, condition, title, description):
        """The group an estimate comes from: the same model, storage and condition; in a
        category whose listings name no models (tyres, bicycles), the same brand and condition.
        A group with fewer than MIN_SAMPLE listings gives no estimate: no averages over other
        models are passed off as this item's price."""
        brand = brand_key(brand)
        if self.index.has_models(category):
            found = self.index.identify(category, brand, title, description)
            key = (category, condition, brand, *found) if found else None
        else:
            key = (category, condition, brand)
        if key is None or not self._enough(key):
            raise EstimateUnavailable(category)
        return key

    def summary(self, key):
        """The estimate for a resolved key. A brand group (tyres, bicycles, strollers) mixes
        different items of one brand: measured on held-out listings its error is several times
        the phones' (docs/validation.md), so it is always low confidence and says so."""
        found = self.summaries[key]
        if len(key) == 5:
            return found
        return replace(found, match="brand", confidence="low")

    def estimate(self, category, brand, condition, title="", description=""):
        return self.summary(
            self.resolve(category, brand, condition, title, description)
        )
