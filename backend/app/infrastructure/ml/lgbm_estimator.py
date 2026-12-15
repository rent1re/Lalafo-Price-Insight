import joblib
from app.application.ports import PriceEstimator, EstimateUnavailable
from app.domain.value_objects import PriceEstimate


class LgbmEstimator(PriceEstimator):
    def __init__(self, path):
        artifact = joblib.load(path)
        self.model = artifact["model"]
        self.stats = artifact["stats"]

    def estimate(self, category, brand, condition, title="", description=""):
        if category not in self.stats:
            raise EstimateUnavailable(category)
        n, spread = self.stats[category]
        price = max(
            1,
            round(
                float(self.model.predict([[category, brand.casefold(), condition]])[0])
            ),
        )
        return PriceEstimate(price, max(1, price - spread), price + spread, n, "low")
