import math

from .value_objects import PriceLabel


class PriceLabeler:
    def __init__(self, low: float = 0.85, high: float = 1.15):
        self.low, self.high = low, high

    def label(self, price: int, market_price: int) -> PriceLabel:
        ratio = price / market_price
        if ratio < self.low:
            return PriceLabel.BELOW_MARKET
        if ratio > self.high:
            return PriceLabel.OVERPRICED
        return PriceLabel.FAIR

    def fair_bounds(self, market_price: int) -> tuple[int, int]:
        """The lowest and highest price in som that still counts as fair (both inclusive)."""
        return math.ceil(market_price * self.low), math.floor(market_price * self.high)
