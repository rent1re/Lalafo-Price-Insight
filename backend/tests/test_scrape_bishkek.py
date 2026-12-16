import sys
from pathlib import Path

ML = Path(__file__).resolve().parents[2] / "ml"
sys.path.insert(0, str(ML))

import scrape_bishkek  # noqa: E402
import validate_dataset  # noqa: E402


def test_parse_enter_kg_produces_valid_ml_rows():
    html = """
    <td>
      <div class="rows">
        <span class="prouct_name">
          <a href="/computers/noutbuki_bishkek/lenovo-1-detail">Lenovo IdeaPad 3 16GB 512GB SSD</a>
        </span>
      </div>
      <div class="rows">
        <span class="price">42500 Сом</span>
      </div>
    </td>
    """
    rows = scrape_bishkek.parse_enter_kg(
        html, "Ноутбуки", "https://enter.kg/computers/noutbuki_bishkek", "2026-12-17"
    )
    assert len(rows) == 1
    row = rows[0].to_row()
    assert row["category"] == "Ноутбуки"
    assert row["brand"] == "Lenovo"
    assert row["storage_gb"] == "512"
    assert row["condition"] == "new"
    assert row["price"] == "42500"
    assert validate_dataset.check_row(row) == []


def test_parse_myphone_kg_produces_valid_ml_rows():
    html = """
    <div class="title">
      <h3>
        <a href="/ru/catalog/cell/i100/iphone_16">Apple<br/> iPhone 16</a>
      </h3>
    </div>
    <div class="params">
      <div class="text"><a href="#" data-price="69000">128Gb</a></div>
    </div>
    <div class="price">
      <span class="price_sp">69 000</span> <span class="som">c</span>
    </div>
    """
    rows = scrape_bishkek.parse_myphone_kg(
        html, "Смартфоны", "https://www.myphone.kg/ru/catalog/cell", "2026-12-17"
    )
    assert len(rows) == 1
    row = rows[0].to_row()
    assert row["category"] == "Смартфоны"
    assert row["brand"] == "Apple"
    assert row["storage_gb"] == "128"
    assert row["price"] == "69000"
    assert validate_dataset.check_row(row) == []


def test_parse_kivano_kg_produces_valid_ml_rows():
    html = """
    <div class="listbox_title oh">
      <strong><a href="/product/view/noutbuk-acer-nitro">Ноутбук Acer Nitro 16GB 512GB SSD</a></strong>
    </div>
    <div class="listbox_price text-center"><strong>179 400 сом</strong></div>
    """
    rows = scrape_bishkek.parse_kivano_kg(
        html, "Ноутбуки", "https://www.kivano.kg/noutbuki", "2026-12-17"
    )
    assert len(rows) == 1
    row = rows[0].to_row()
    assert row["brand"] == "Acer"
    assert row["storage_gb"] == "512"
    assert row["price"] == "179400"
    assert row["source_url"] == "https://www.kivano.kg/product/view/noutbuk-acer-nitro"
    assert validate_dataset.check_row(row) == []


def test_parse_softech_kg_produces_valid_ml_rows():
    html = """
    <a href="https://softech.kg/smartfon-apple-iphone-16-256gb/" class="ds-module-title fw-500 dark-text">
      Смартфон Apple iPhone 16 256GB
    </a>
    <div class="ds-module-price"><div class="ds-price-new fsz-20">79 900сом</div></div>
    """
    rows = scrape_bishkek.parse_softech_kg(
        html, "Смартфоны", "https://softech.kg/phones/apple-smartphone/", "2026-12-17"
    )
    assert len(rows) == 1
    row = rows[0].to_row()
    assert row["brand"] == "Apple"
    assert row["storage_gb"] == "256"
    assert row["price"] == "79900"
    assert validate_dataset.check_row(row) == []
