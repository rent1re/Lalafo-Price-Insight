import joblib
from app.application.ports import PriceEstimator
from app.domain.value_objects import PriceEstimate
from .baseline_estimator import BaselineEstimator


def confidence(sample_size: int, price: int, low: int, high: int) -> str:
    """How much to trust a model estimate (KAN-12).

    Two signals, both must hold: how many real listings of the same model the training data had,
    and how wide the predicted range is compared with the price. A wide range means the model
    itself is unsure, even for a well-covered model.
    """
    width = (high - low) / price
    if sample_size >= 50 and width <= 0.3:
        return "high"
    if sample_size >= 10 and width <= 0.5:
        return "medium"
    return "low"


class LgbmEstimator(PriceEstimator):
    """Quantile LightGBM for a known model and storage; the baseline for everything coarser."""

    def __init__(self, path, dataset_path):
        models = joblib.load(path)
        self.model = models["model"]
        # Artifacts from before KAN-11 have only the price model: fall back to the baseline spread.
        self.low, self.high = models.get("low"), models.get("high")
        self.baseline = BaselineEstimator(dataset_path)

    def estimate(self, category, brand, condition, title="", description=""):
        key = self.baseline.resolve(category, brand, condition, title, description)
        summary = self.baseline.summaries[key]
        if len(key) != 5:
            return summary
        _, condition, _, model, storage = key
        x = [[category, brand.strip().casefold(), model, storage, condition]]
        price = max(1, round(float(self.model.predict(x)[0])))
        if self.low is not None and self.high is not None:
            low, high = sorted(round(float(m.predict(x)[0])) for m in (self.low, self.high))
        else:
            spread = (summary.range_max - summary.range_min) // 2
            low, high = price - spread, price + spread
        # Separately trained quantiles can cross the median: the range always contains the price.
        low, high = max(1, min(low, price)), max(high, price)
        return PriceEstimate(
            price, low, high, summary.sample_size,
            confidence(summary.sample_size, price, low, high),
        )
