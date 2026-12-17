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
SPREAD_SEEDS = range(10)
DEMO = ML / "data/demo.csv"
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


class Service:
    """What the API answers: real listings first, the demo data's exact model when the real
    sample has fewer than 3 listings of the model and condition. Mirrors EstimatePrice._price."""

    def __init__(self, real, demo):
        self.markets = (real, demo)

    def estimate(self, *args):
        fallback = None
        for market in self.markets:
            try:
                found = market.estimate(*args)
            except EstimateUnavailable:
                continue
            if found.match == "model":
                return found
            fallback = fallback or found
        if fallback is None:
            raise EstimateUnavailable(args[0])
        return fallback


def by_category(estimator, test: pd.DataFrame) -> dict:
    return {
        category: metrics(predict(estimator, part), len(part))
        for category, part in test.groupby("category")
    }


def check(path: Path) -> pd.DataFrame:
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
    return pd.DataFrame(rows)


def run(df: pd.DataFrame) -> tuple[int, int, dict, dict]:
    """Train on one split, measure on the held-out part: overall and by category."""
    train_df, test_df = split(df)
    with tempfile.TemporaryDirectory() as tmp:
        train_csv = Path(tmp) / "train.csv"
        train_df.to_csv(train_csv, index=False)
        baseline = BaselineEstimator(train_csv)
        model_path = train.save(train.fit(train.load(train_csv)), Path(tmp) / "artifacts")
        lgbm = LgbmEstimator(model_path, train_csv)
        service = Service(baseline, BaselineEstimator(DEMO))
        estimators = (("baseline", baseline), ("lgbm", lgbm), ("сервис: baseline + демо", service))
        results = {name: metrics(predict(e, test_df), len(test_df)) for name, e in estimators}
        categories = {name: by_category(e, test_df) for name, e in estimators if name != "lgbm"}
    return len(train_df), len(test_df), results, categories


def evaluate(path: Path, spread: bool = False) -> dict:
    df = check(path)
    n_train, n_test, results, categories = run(df)
    report = dict(
        dataset=path,
        rows=len(df),
        train=n_train,
        test=n_test,
        categories=df.category.value_counts().to_dict(),
        results=results,
        by_category=categories,
    )
    if spread:
        global SEED
        seed, runs = SEED, []
        try:
            for SEED in SPREAD_SEEDS:
                runs.append(run(df)[2])
        finally:
            SEED = seed
        report["spread"] = runs
    return report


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


def category_table(report: dict) -> str:
    lines = [
        "| Категория | Оценщик | Оценено из отложенных | MAPE | В пределах ±15% |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for name, cats in report["by_category"].items():
        for category, m in sorted(cats.items()):
            lines.append(
                f"| {category} | {name} | {m['covered']} из {m['total']} | {fmt(m['mape'], '%')} | {fmt(m['within'], '%')} |"
            )
    return "\n".join(lines)


def spread_text(report: dict) -> str:
    runs = report.get("spread")
    if not runs:
        return ""
    lines = [f"**Устойчивость.** То же на {len(runs)} разных разбиениях (seed 0–{len(runs) - 1}):", ""]
    for name in runs[0]:
        mape = [r[name]["mape"] for r in runs if r[name]["mape"] is not None]
        within = [r[name]["within"] for r in runs if r[name]["within"] is not None]
        lines.append(
            f"- {name}: MAPE {fmt(min(mape), '%')}–{fmt(max(mape), '%')} (в среднем {fmt(sum(mape) / len(mape), '%')}), "
            f"в пределах ±15% {fmt(min(within), '%')}–{fmt(max(within), '%')} (в среднем {fmt(sum(within) / len(within), '%')})."
        )
    wins = sum(r["baseline"]["mape"] < r["lgbm"]["mape"] for r in runs)
    lines.append(f"- baseline точнее lgbm по MAPE в {wins} разбиениях из {len(runs)}.")
    return "\n".join(lines) + "\n"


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
- Покрытие: для скольких отложенных объявлений оценщик вернул цену. Остальные дали бы 503 «нет данных»: в их группе меньше 3 объявлений. Метрики считаются только по оценённым.

{table(report)}

«сервис: baseline + демо» — то, что отвечает API: реальные объявления, а если в них нет этой модели (или этого состояния), точная модель из демо-данных. Демо-данные синтетические и в проверке не участвуют, только подменяют модели, которых нет в обучающей части.

По категориям (seed {SEED}):

{category_table(report)}

{spread_text(report)}
**Как читать.** MAE — средняя ошибка в сомах. MAPE — средняя ошибка в процентах от реальной цены. «В пределах ±15%» — доля оценок, которые отличаются от цены объявления не больше чем на 15%. Это та же граница, что у метки «в рынке». «Цена в диапазоне» — как часто реальная цена попадает в показанный типичный диапазон (25–75-й процентили): у честного диапазона это около 50%, сильно больше — диапазон слишком широкий, сильно меньше — слишком узкий.

**Ограничения.** Цена объявления — это цена, которую попросил продавец, а не цена сделки. Выборка небольшая, поэтому цифры показывают порядок ошибки, а не гарантию. Состояние берётся только из заголовка, где продавец его указал.
"""


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", type=Path, nargs="?", default=ML / "data/listings.csv")
    parser.add_argument("--out", type=Path, default=ROOT / "docs/validation.md")
    parser.add_argument("--spread", action="store_true", help="повторить на 10 разбиениях (медленно)")
    args = parser.parse_args(argv)
    if not args.path.exists():
        raise SystemExit(
            f"Нет файла {args.path}. Соберите реальные объявления по шаблону "
            "ml/data/real_sample.template.csv и проверьте их ml/validate_dataset.py --out."
        )
    report = evaluate(args.path, spread=args.spread)
    print(table(report))
    args.out.write_text(markdown(report), encoding="utf-8")
    print(f"Отчёт записан в {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
