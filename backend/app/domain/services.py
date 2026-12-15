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
