"""Train the LightGBM price model. Run from any working directory.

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


def load(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype={"storage_gb": str}, keep_default_na=False)
    df["brand"] = df.brand.str.casefold()
    return df


def fit(df: pd.DataFrame):
    model = make_pipeline(
        OneHotEncoder(handle_unknown="ignore", sparse_output=False),
        LGBMRegressor(
            n_estimators=220,
            min_child_samples=2,
            random_state=42,
            n_jobs=1,
            verbosity=-1,
        ),
    )
    model.fit(df[FEATURES].to_numpy(), df.price)
    return model


def save(model, artifacts: Path) -> Path:
    artifacts.mkdir(parents=True, exist_ok=True)
    path = artifacts / "model.joblib"
    joblib.dump({"model": model}, path)
    return path


def train(root: Path, dataset: str = "demo.csv"):
    return save(fit(load(root / "data" / dataset)), root / "artifacts")


if __name__ == "__main__":
    train(Path(__file__).resolve().parent, os.getenv("DATASET", "demo.csv"))
