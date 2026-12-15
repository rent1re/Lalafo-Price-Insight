import pandas as pd
from app.application.ports import PriceEstimator, EstimateUnavailable
from app.domain.value_objects import PriceEstimate


class BaselineEstimator(PriceEstimator):
    def __init__(self, csv_path):
        df = pd.read_csv(csv_path)
        if df.empty or df.price.isna().any() or (df.price < 1).any():
            raise ValueError("Expected positive prices")
        self.categories = {key: self._summary(g) for key, g in df.groupby("category")}
        self.brands = {
            key: self._summary(g)
            for key, g in df.groupby(["category", df.brand.str.casefold()])
            if len(g) >= 10
        }

    @staticmethod
    def _summary(group):
        low, market, high = map(int, group.price.quantile([0.25, 0.5, 0.75]))
        n = len(group)
        return PriceEstimate(
            market, low, high, n, "high" if n >= 50 else "medium" if n >= 10 else "low"
        )

    def estimate(self, category, brand, condition, title="", description=""):
        result = self.brands.get(
            (category, brand.casefold()), self.categories.get(category)
        )
        if result is None:
            raise EstimateUnavailable(category)
        return result
