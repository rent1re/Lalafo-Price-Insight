"""Measure price estimates on a held-out part of the real, hand-collected sample.

Usage (from the repository root, after ml/validate_dataset.py ... --out ml/data/listings.csv):
    python ml/evaluate.py                      # ml/data/listings.csv
    python ml/evaluate.py path/to/sample.csv

The sample is split once with a fixed seed. Both estimators learn only from the training part,
using the same classes the API runs (BaselineEstimator, LgbmEstimator). The script prints a table
and writes docs/validation.md. Synthetic data (no source_url column, such as demo.csv) is refused:
its prices are generated, so any metric on it would say nothing about the market.
"""

import argparse
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

import pandas as pd
from sklearn.model_selection import GroupShuffleSplit

ML = Path(__file__).resolve().parent
ROOT = ML.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ML))

from app.application.ports import EstimateUnavailable  # noqa: E402
from app.infrastructure.ml.baseline_estimator import BaselineEstimator  # noqa: E402
from app.infrastructure.ml.lgbm_estimator import LgbmEstimator  # noqa: E402
import train  # noqa: E402
import validate_dataset  # noqa: E402

SEED = 42
TEST_SHARE = 0.25
MIN_ROWS = 40
TOLERANCE = 0.15


def metrics(pairs: list[tuple], total: int) -> dict:
    """pairs: (real price, estimate[, range_min, range_max])."""
    if not pairs:
        return dict(covered=0, total=total, mae=None, mape=None, within=None, in_range=None)
    ranged = [p for p in pairs if len(p) == 4]
    pairs = [p[:2] for p in pairs]
    errors = [abs(pred - real) for real, pred in pairs]
    return dict(
        covered=len(pairs),
        total=total,
        mae=sum(errors) / len(pairs),
        mape=sum(e / real for e, (real, _) in zip(errors, pairs)) / len(pairs),
        within=sum(e <= TOLERANCE * real for e, (real, _) in zip(errors, pairs))
        / len(pairs),
        # How often the real price falls inside the shown range: about 50% for honest quartiles.
        in_range=sum(low <= real <= high for real, _, low, high in ranged) / len(ranged)
        if ranged
        else None,
    )


def predict(estimator, test: pd.DataFrame) -> list[tuple[int, int, int, int]]:
    pairs = []
    for row in test.itertuples():
        try:
            estimate = estimator.estimate(
                row.category, row.brand, row.condition, row.title, row.description
            )
        except EstimateUnavailable:
            continue
        pairs.append(
            (int(row.price), estimate.market_price, estimate.range_min, estimate.range_max)
        )
    return pairs


def same_post(title: str) -> str:
    """Titles that differ only in case, spaces or punctuation: one seller's repeated post."""
    return " ".join(re.findall(r"\w+", title.casefold()))


def split(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Hold out whole groups of repeated posts, so no listing is both learned and tested.

    A shop posts one template title under many links with prices a few som apart; a random split
    would put copies on both sides and make the error look smaller than it is. The same model on
    both sides is not a leak: pricing a new listing of a known model is the task.
    """
    groups = df.title.map(same_post)
    splitter = GroupShuffleSplit(n_splits=1, test_size=TEST_SHARE, random_state=SEED)
    train_idx, test_idx = next(splitter.split(df, groups=groups))
    train_df, test_df = df.iloc[train_idx], df.iloc[test_idx]
    assert not set(train_df.source_url) & set(test_df.source_url)
    assert not set(groups.iloc[train_idx]) & set(groups.iloc[test_idx])
    return train_df, test_df


def evaluate(path: Path) -> dict:
    rows, errors = validate_dataset.validate(path)
    if errors:
        raise SystemExit(
            "Выборка не прошла проверку, сначала исправьте ошибки:\n"
            + "\n".join(errors[:20])
        )
    if len(rows) < MIN_ROWS:
        raise SystemExit(
            f"Строк {len(rows)}, нужно хотя бы {MIN_ROWS}, иначе метрики случайны."
        )
    df = pd.DataFrame(rows)
    train_df, test_df = split(df)
    with tempfile.TemporaryDirectory() as tmp:
        train_csv = Path(tmp) / "train.csv"
        train_df.to_csv(train_csv, index=False)
        baseline = BaselineEstimator(train_csv)
        model_path = train.save(train.fit(train.load(train_csv)), Path(tmp) / "artifacts")
        lgbm = LgbmEstimator(model_path, train_csv)
        results = {
            name: metrics(predict(estimator, test_df), len(test_df))
            for name, estimator in (("baseline", baseline), ("lgbm", lgbm))
        }
    return dict(
        dataset=path,
        rows=len(df),
        train=len(train_df),
        test=len(test_df),
        categories=df.category.value_counts().to_dict(),
        results=results,
    )


def fmt(value, kind):
    if value is None:
        return "—"
    if kind == "som":
        return f"{round(value):,}".replace(",", " ") + " сом"
    return f"{value * 100:.1f}%"


def table(report: dict) -> str:
    lines = [
        "| Оценщик | Покрытие | MAE | MAPE | В пределах ±15% | Цена в диапазоне |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, m in report["results"].items():
        lines.append(
            f"| {name} | {m['covered']} из {m['total']} | {fmt(m['mae'], 'som')} "
            f"| {fmt(m['mape'], '%')} | {fmt(m['within'], '%')} | {fmt(m['in_range'], '%')} |"
        )
    return "\n".join(lines)


def markdown(report: dict) -> str:
    try:
        dataset = report["dataset"].resolve().relative_to(ROOT).as_posix()
    except ValueError:
        dataset = report["dataset"].name
    categories = ", ".join(f"{k}: {v}" for k, v in report["categories"].items())
    return f"""# Проверка оценки цены на реальных объявлениях

Сгенерировано `python ml/evaluate.py` {date.today().isoformat()}. Не редактируйте вручную, перезапустите скрипт.

- Выборка: `{dataset}`, {report['rows']} объявлений Lalafo со ссылками на источник ({categories}). Как собраны и очищены: `docs/data-collection.md`.
- Разбиение: {report['train']} для обучения, {report['test']} отложено (доля {TEST_SHARE:.0%} групп, seed {SEED}). Объявления с одинаковым заголовком (повторы одного продавца) целиком попадают в одну часть, ссылки не пересекаются: оценщики не видели отложенные объявления и их копии.
- Покрытие: для скольких отложенных объявлений оценщик вернул цену. Остальные дали бы 503 «нет данных».

{table(report)}

**Как читать.** MAE — средняя ошибка в сомах. MAPE — средняя ошибка в процентах от реальной цены. «В пределах ±15%» — доля оценок, которые отличаются от цены объявления не больше чем на 15%. Это та же граница, что у метки «в рынке». «Цена в диапазоне» — как часто реальная цена попадает в показанный типичный диапазон (25–75-й процентили): у честного диапазона это около 50%, сильно больше — диапазон слишком широкий, сильно меньше — слишком узкий.

**Ограничения.** Цена объявления — это цена, которую попросил продавец, а не цена сделки. Выборка небольшая, поэтому цифры показывают порядок ошибки, а не гарантию. Состояние берётся только из заголовка, где продавец его указал.
"""


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", type=Path, nargs="?", default=ML / "data/listings.csv")
    parser.add_argument("--out", type=Path, default=ROOT / "docs/validation.md")
    args = parser.parse_args(argv)
    if not args.path.exists():
        raise SystemExit(
            f"Нет файла {args.path}. Соберите реальные объявления по шаблону "
            "ml/data/real_sample.template.csv и проверьте их ml/validate_dataset.py --out."
        )
    report = evaluate(args.path)
    print(table(report))
    args.out.write_text(markdown(report), encoding="utf-8")
    print(f"Отчёт записан в {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
