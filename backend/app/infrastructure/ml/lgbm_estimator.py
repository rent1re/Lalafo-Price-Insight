import joblib
from app.application.ports import PriceEstimator
from app.domain.value_objects import PriceEstimate
from .baseline_estimator import BaselineEstimator


class LgbmEstimator(PriceEstimator):
    def __init__(self, path):
        self.model = joblib.load(path)["model"]
        self.baseline = BaselineEstimator(path.parent.parent / "data/demo.csv")

    def estimate(self, category, brand, condition, title="", description=""):
        key = self.baseline.resolve(category, brand, condition, title, description)
        summary = self.baseline.summaries[key]
        if len(key) != 5:
            return summary
        _, condition, _, model, storage = key
        prediction = self.model.predict(
            [[category, brand.strip().casefold(), model, storage, condition]]
        )[0]
        price = max(1, round(float(prediction)))
        spread = (summary.range_max - summary.range_min) // 2
        return PriceEstimate(
            price, max(1, price - spread), price + spread, summary.sample_size, "low"
        )
