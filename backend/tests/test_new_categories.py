"""Watches, consoles and tablets by model; tyres, bicycles and strollers by brand and condition."""
import pytest

from app.application.ports import EstimateUnavailable
from app.infrastructure.ml.baseline_estimator import BaselineEstimator


def rows(category, brand, model, n, price, storage=""):
    return [
        dict(category=category, brand=brand, condition="used", model=model, storage_gb=storage,
             price=price + 100 * i)
        for i in range(n)
    ]


ESTIMATOR = BaselineEstimator(
    rows("Смарт-часы", "Apple", "Apple Watch Series 9", 5, 20000)
    + rows("Игровые приставки", "Sony", "PlayStation 5", 6, 40000)
    + rows("Планшеты", "Apple", "iPad 10", 5, 24000, "64")
    + rows("Шины", "Michelin", "", 3, 12000)
)


@pytest.mark.parametrize(
    "category, brand, title, model",
    [
        ("Смарт-часы", "Apple", "Apple Watch 9 45 мм", "Apple Watch Series 9"),
        ("Смарт-часы", "apple", "Часы эпл вотч series 9", "Apple Watch Series 9"),
        ("Игровые приставки", "Sony", "PS5 slim с двумя джойстиками", "PlayStation 5"),
        ("Игровые приставки", "Sony", "Плейстейшн 5", "PlayStation 5"),
        ("Планшеты", "Apple", "iPad 10 64 ГБ", "iPad 10"),
    ],
)
def test_models_are_recognized_as_sellers_write_them(category, brand, title, model):
    found = ESTIMATOR.estimate(category, brand, "used", title)
    assert found.match == "model" and found.sample_size >= 5, title


def test_brand_only_category_with_three_listings_is_a_rough_estimate():
    found = ESTIMATOR.estimate("Шины", "MICHELIN", "used", "Зимние шины R16")
    assert found.match == "brand" and found.confidence == "low" and found.sample_size == 3


def test_brand_only_estimate_stays_low_confidence_with_many_listings():
    est = BaselineEstimator(rows("Велосипеды", "Merida", "", 40, 15000))
    found = est.estimate("Велосипеды", "Merida", "used", "Велосипед Merida Big Nine")
    assert found.sample_size == 40 and found.confidence == "low" and found.match == "brand"


def test_new_category_without_data_says_so():
    with pytest.raises(EstimateUnavailable):
        ESTIMATOR.estimate("Велосипеды", "Trek", "used", "Велосипед Trek")
    with pytest.raises(EstimateUnavailable):
        ESTIMATOR.estimate("Смарт-часы", "Apple", "used", "Apple Watch Ultra 2")
