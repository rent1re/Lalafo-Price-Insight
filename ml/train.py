"""Train a demo model. Run from any working directory."""

import os
from pathlib import Path
import joblib
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder


def train(root: Path, dataset: str = "demo.csv"):
    df = pd.read_csv(
        root / "data" / dataset, dtype={"storage_gb": str}, keep_default_na=False
    )
    df["brand"] = df.brand.str.casefold()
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
    model.fit(
        df[["category", "brand", "model", "storage_gb", "condition"]].to_numpy(),
        df.price,
    )
    (root / "artifacts").mkdir(exist_ok=True)
    joblib.dump({"model": model}, root / "artifacts/model.joblib")


if __name__ == "__main__":
    train(Path(__file__).resolve().parent, os.getenv("DATASET", "demo.csv"))
