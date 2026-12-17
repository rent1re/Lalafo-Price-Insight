from dataclasses import dataclass
from enum import StrEnum


class Condition(StrEnum):
    NEW = "new"
    LIKE_NEW = "like_new"
    USED = "used"
    BROKEN = "broken"


class ListingSource(StrEnum):
    USER = "user"  # published through the API by a signed-in user
    LALAFO = "lalafo"  # real listing collected from lalafo.kg, with source_url
    SYNTHETIC = "synthetic"  # generated demo data (ml/data/demo.csv)


class PriceLabel(StrEnum):
    BELOW_MARKET = "below_market"
    FAIR = "fair"
    OVERPRICED = "overpriced"


@dataclass(frozen=True)
class PriceEstimate:
    market_price: int
    range_min: int
    range_max: int
    sample_size: int
    confidence: str
    # What the estimate was built from: the exact model, or a fallback to all listings
    # of the brand or the category when the model is not recognized.
    match: str = "model"

    def __post_init__(self):
        if (
            not 0 < self.range_min <= self.market_price <= self.range_max
            or self.sample_size < 0
            or self.confidence not in {"low", "medium", "high"}
            or self.match not in {"model", "brand", "category"}
        ):
            raise ValueError("Invalid price estimate")

    @property
    def quick_sale_price(self) -> int:
        """Price to sell fast: the lower edge of the typical range.

        For the baseline that is the 25th percentile of similar listings: three in four
        of them ask more, so a buyer comparing offers sees this one among the cheapest.
        """
        return self.range_min
