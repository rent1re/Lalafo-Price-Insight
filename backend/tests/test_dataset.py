from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app

HEADER = "category,brand,model,storage_gb,condition,title,description,price\n"


def test_dataset_selects_csv(tmp_path, monkeypatch):
    (tmp_path / "data").mkdir()
    rows = "".join(
        f"Ноутбуки,Lenovo,ThinkPad,,used,ThinkPad,,{p}\n" for p in (1000, 2000, 3000)
    )
    (tmp_path / "data/custom.csv").write_text(HEADER + rows, encoding="utf-8")
    monkeypatch.setenv("DATASET", "custom.csv")
    monkeypatch.setenv("ML_DIR", str(tmp_path))
    settings = Settings.from_env()
    assert settings.dataset_path == tmp_path / "data/custom.csv"
    with TestClient(create_app(settings)) as c:
        body = dict(category="Ноутбуки", brand="Lenovo", condition="used", title="ThinkPad")
        estimate = c.post("/api/estimate", json=body).json()
        assert estimate["market_price"] == 2000
        assert estimate["sample_size"] == 3


def test_dataset_defaults_to_demo(monkeypatch):
    monkeypatch.delenv("DATASET", raising=False)
    assert Settings.from_env().dataset == "demo.csv"
