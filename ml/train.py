"""Train the LightGBM price models. Run from any working directory.

Three quantile regressions on the same features: the median is the market price, the 25th and
75th percentiles are the typical range, the same quartiles the baseline shows (KAN-11).
DATASET selects the CSV in ml/data (default demo.csv).
"""

import os
from pathlib import Path
import joblib
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

FEATURES = ["category", "brand", "model", "storage_gb", "condition"]
# Artifact key -> quantile. "model" keeps its old name so older code still finds the price model.
QUANTILES = {"model": 0.5, "low": 0.25, "high": 0.75}


def load(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype={"storage_gb": str}, keep_default_na=False)
    df["brand"] = df.brand.str.casefold()
    return df


def quantile_model(alpha: float):
    return make_pipeline(
        OneHotEncoder(handle_unknown="ignore", sparse_output=False),
        LGBMRegressor(
            objective="quantile",
            alpha=alpha,
            n_estimators=220,
            min_child_samples=2,
            random_state=42,
            n_jobs=1,
            verbosity=-1,
        ),
    )


def fit(df: pd.DataFrame) -> dict:
    x = df[FEATURES].to_numpy()
    return {name: quantile_model(a).fit(x, df.price) for name, a in QUANTILES.items()}


def save(models: dict, artifacts: Path) -> Path:
    artifacts.mkdir(parents=True, exist_ok=True)
    path = artifacts / "model.joblib"
    joblib.dump(models, path)
    return path


def train(root: Path, dataset: str = "demo.csv"):
    return save(fit(load(root / "data" / dataset)), root / "artifacts")


if __name__ == "__main__":
    train(Path(__file__).resolve().parent, os.getenv("DATASET", "demo.csv"))
