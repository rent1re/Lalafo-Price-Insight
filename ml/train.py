"""Train a demo model. Run from any working directory."""

from pathlib import Path
import joblib
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder


def train(root: Path):
    df = pd.read_csv(root / "data/demo.csv")
    df["brand"] = df.brand.str.casefold()
    model = make_pipeline(
        OneHotEncoder(handle_unknown="ignore", sparse_output=False),
        LGBMRegressor(
            n_estimators=80,
            min_child_samples=2,
            random_state=42,
            n_jobs=1,
            verbosity=-1,
        ),
    )
    model.fit(df[["category", "brand", "condition"]].to_numpy(), df.price)
    stats = {
        key: (len(g), int((g.price.quantile(0.75) - g.price.quantile(0.25)) / 2))
        for key, g in df.groupby("category")
    }
    (root / "artifacts").mkdir(exist_ok=True)
    joblib.dump({"model": model, "stats": stats}, root / "artifacts/model.joblib")


if __name__ == "__main__":
    train(Path(__file__).resolve().parent)
