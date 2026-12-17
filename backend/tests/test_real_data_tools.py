"""Mechanics of ml/validate_dataset.py and ml/evaluate.py on generated fixtures.

The fixture rows only exercise the code path; they are not market data.
"""

import csv
import sys
from pathlib import Path

import pytest

ML = Path(__file__).resolve().parents[2] / "ml"
sys.path.insert(0, str(ML))
import validate_dataset  # noqa: E402

COLUMNS = validate_dataset.COLUMNS
GOOD = dict(
    source_url="https://example.com/ad/1",
    collected_at="2026-12-16",
    category="Смартфоны",
    brand="Apple",
    model="iPhone 15 Pro Max",
    storage_gb="256",
    condition="used",
    title="iPhone 15 Pro Max 256 ГБ",
    description="",
    price="60000",
)


def write(path, rows, columns=COLUMNS):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, columns)
        w.writeheader()
        w.writerows(rows)
    return path


def test_template_matches_validator_and_categories():
    rows, errors = validate_dataset.validate(ML / "data/real_sample.template.csv")
    assert errors == [] and len(rows) == 1
    from app.infrastructure.db.seed import StaticCategories

    assert validate_dataset.CATEGORIES == set(StaticCategories().list())


def test_validator_reports_each_problem(tmp_path):
    bad = [
        GOOD,
        GOOD | {"price": "0"},
        GOOD | {"source_url": "https://example.com/ad/2", "condition": "ok"},
        GOOD | {"source_url": "lalafo", "category": "Машины"},
        GOOD | {"source_url": "https://example.com/ad/3", "collected_at": "16.12"},
    ]
    rows, errors = validate_dataset.validate(write(tmp_path / "s.csv", bad))
    assert rows == [GOOD]
    text = "\n".join(errors)
    for expected in ("строка 3: source_url повторяет строку 2", "строка 3: price",
                     "строка 4: condition", "строка 5: category", "строка 5: source_url",
                     "строка 6: collected_at"):
        assert expected in text
    out = tmp_path / "listings.csv"
    assert validate_dataset.main([str(tmp_path / "s.csv"), "--out", str(out)]) == 1
    assert list(csv.DictReader(out.open(encoding="utf-8"))) == [GOOD]


def test_validator_needs_source_url_column(tmp_path):
    path = write(tmp_path / "s.csv", [], [c for c in COLUMNS if c != "source_url"])
    assert validate_dataset.validate(path)[1] == ["нет колонок: source_url"]


@pytest.fixture
def evaluate():
    pytest.importorskip("lightgbm")
    import evaluate

    return evaluate


def test_evaluate_refuses_synthetic_and_small_samples(evaluate, tmp_path):
    with pytest.raises(SystemExit, match="source_url"):
        evaluate.evaluate(ML / "data/demo.csv")
    rows = [GOOD | {"source_url": f"https://example.com/ad/{i}"} for i in range(10)]
    with pytest.raises(SystemExit, match="нужно хотя бы"):
        evaluate.evaluate(write(tmp_path / "s.csv", rows))


def test_evaluate_writes_report(evaluate, tmp_path):
    rows = [
        GOOD | {"source_url": f"https://example.com/ad/{i}", "price": str(55000 + 500 * (i % 20)),
                "title": f"{GOOD['title']} #{i}"}
        for i in range(60)
    ]
    sample = write(tmp_path / "s.csv", rows)
    out = tmp_path / "validation.md"
    assert evaluate.main([str(sample), "--out", str(out)]) == 0
    report = out.read_text(encoding="utf-8")
    assert "| baseline | 15 из 15 |" in report
    assert "| lgbm | 15 из 15 |" in report
    assert "45 для обучения, 15 отложено" in report
    result = evaluate.evaluate(sample)["results"]["baseline"]
    assert 0 <= result["mape"] < 0.2 and 0 <= result["within"] <= 1
    assert 0 <= result["in_range"] <= 1


def test_evaluate_keeps_repeated_posts_on_one_side(evaluate):
    import pandas as pd

    titles = [f"iPhone 15 Pro Max 256 продавец {i % 12}" for i in range(60)]
    titles[:10] = ["IPhone 15 Pro Max, Новый, 256 ГБ!"] * 5 + ["iphone 15 pro max новый 256 гб"] * 5
    df = pd.DataFrame(dict(title=titles, source_url=[f"https://example.com/ad/{i}" for i in range(60)]))
    train, test = evaluate.split(df)
    groups = lambda part: {evaluate.same_post(t) for t in part.title}
    assert not groups(train) & groups(test)
    assert len(train) + len(test) == 60 and 0 < len(test) < 30


def test_service_row_uses_the_demo_model_the_real_sample_lacks(evaluate):
    from app.infrastructure.ml.baseline_estimator import BaselineEstimator

    real = BaselineEstimator([GOOD | {"price": "55000"}] * 3)  # knows only one model
    demo = BaselineEstimator(evaluate.DEMO)
    service = evaluate.Service(real, demo)
    other = service.estimate("Смартфоны", "Apple", "used", "iPhone 13 128", "")  # demo only
    assert other.match == "model" and other == demo.estimate("Смартфоны", "Apple", "used", "iPhone 13 128")
    same = service.estimate("Смартфоны", "Apple", "used", GOOD["title"], "")
    assert same.market_price == 55000


def test_report_has_the_service_row_and_categories(evaluate, tmp_path):
    rows = [
        GOOD | {"source_url": f"https://example.com/ad/{i}", "price": str(55000 + 500 * (i % 20)),
                "title": f"{GOOD['title']} #{i}"}
        for i in range(60)
    ]
    out = tmp_path / "validation.md"
    assert evaluate.main([str(write(tmp_path / "s.csv", rows)), "--out", str(out)]) == 0
    report = out.read_text(encoding="utf-8")
    assert "| сервис: baseline + демо | 15 из 15 |" in report
    assert "| Смартфоны | baseline | " in report
    assert " из 15 |" in report  # coverage of the 15 held-out phones
