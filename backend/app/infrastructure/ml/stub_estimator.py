from app.application.ports import PriceEstimator
from app.domain.value_objects import PriceEstimate


class StubEstimator(PriceEstimator):
    def estimate(self, category, brand, condition, title="", description=""):
        return PriceEstimate(10000, 8000, 12000, 0, "low")
