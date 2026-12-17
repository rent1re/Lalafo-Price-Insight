"""Quantile LightGBM (KAN-11) and its confidence (KAN-12), trained on generated fixtures.

The fixture rows only exercise the code path; they are not market data.
"""

import csv
import sys
from pathlib import Path

import joblib
import pytest

ML = Path(__file__).resolve().parents[2] / "ml"
sys.path.insert(0, str(ML))
import train  # noqa: E402
from app.infrastructure.ml.lgbm_estimator import LgbmEstimator, confidence  # noqa: E402

COLUMNS = ["category", "brand", "model", "storage_gb", "condition", "title", "description", "price"]


def rows(model, storage, base, n):
    # Prices spread ±10% around base, so quartiles are about ±5%.
    return [
        dict(category="Смартфоны", brand="Apple", model=model, storage_gb=storage,
             condition="used", title=f"{model} {storage} ГБ", description="",
             price=round(base * (0.9 + 0.2 * i / (n - 1))))
        for i in range(n)
    ]


@pytest.fixture(scope="module")
def estimator(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("lgbm")
    path = tmp / "train.csv"
    data = rows("iPhone 13", "128", 24000, 60) + rows("iPhone 15 Pro Max", "256", 60000, 12)
    with open(path, "w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, COLUMNS)
        writer.writeheader()
        writer.writerows(data)
    model_path = train.save(train.fit(train.load(path)), tmp / "artifacts")
    return LgbmEstimator(model_path, path), model_path, path


def test_artifact_has_three_quantile_models(estimator):
    _, model_path, _ = estimator
    models = joblib.load(model_path)
    assert set(models) == {"model", "low", "high"}
    assert models["low"][-1].alpha == 0.25 and models["high"][-1].alpha == 0.75


def test_range_comes_from_the_model_and_contains_the_price(estimator):
    lgbm, _, _ = estimator
    e = lgbm.estimate("Смартфоны", "Apple", "used", "iPhone 13 128 ГБ")
    assert e.range_min <= e.market_price <= e.range_max
    assert 21000 < e.market_price < 27000
    assert e.range_min < e.market_price < e.range_max  # a real range, not a point
    assert e.sample_size == 60 and e.confidence == "high"
    pro = lgbm.estimate("Смартфоны", "Apple", "used", "iPhone 15 Pro Max 256 ГБ")
    assert pro.market_price > e.market_price
    assert pro.confidence == "medium"  # only 12 listings of that model


def test_old_artifact_with_only_the_price_model_still_works(estimator, tmp_path):
    _, model_path, data = estimator
    old = tmp_path / "old.joblib"
    joblib.dump({"model": joblib.load(model_path)["model"]}, old)
    e = LgbmEstimator(old, data).estimate("Смартфоны", "Apple", "used", "iPhone 13 128 ГБ")
    assert e.range_min <= e.market_price <= e.range_max


@pytest.mark.parametrize(
    "n, low, high, expected",
    [
        (60, 95, 105, "high"),
        (60, 70, 130, "low"),     # well covered, but the model is unsure
        (60, 80, 120, "medium"),
        (12, 95, 105, "medium"),
        (5, 99, 101, "medium"),   # 5 listings is enough for an ordinary estimate
        (4, 99, 101, "low"),      # narrow, but too few listings
    ],
)
def test_confidence_needs_both_data_and_a_narrow_range(n, low, high, expected):
    assert confidence(n, 100, low, high) == expected
