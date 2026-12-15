"""Build synthetic listings from editable reference prices in KGS."""

import csv
from pathlib import Path

DATA = Path(__file__).parent / "data"
# Prices are illustrative. Five offers per condition keep the middle price stable.
CONDITIONS = {
    "used": (
        100,
        [
            "Заметные потёртости",
            "Без коробки",
            "Всё работает",
            "С коробкой",
            "Полный комплект",
        ],
    ),
    "new": (
        125,
        [
            "Без гарантии",
            "Заводская упаковка",
            "Не распакован",
            "Есть чек",
            "С гарантией магазина",
        ],
    ),
    "like_new": (
        112,
        [
            "Без упаковки",
            "Без следов износа",
            "Пользовались неделю",
            "Есть чек",
            "На гарантии",
        ],
    ),
    "broken": (
        30,
        [
            "На запчасти",
            "После попадания воды",
            "Не включается",
            "Не заряжается",
            "Требуется замена аккумулятора",
        ],
    ),
}


def generate():
    with (DATA / "catalog.csv").open(encoding="utf-8") as source, (
        DATA / "demo.csv"
    ).open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(
            [
                "category",
                "brand",
                "model",
                "storage_gb",
                "condition",
                "title",
                "description",
                "price",
            ]
        )
        for category, brand, model, storage, used in list(csv.reader(source))[1:]:
            title = model + (f" {storage} ГБ" if storage else "")
            for condition, (factor, notes) in CONDITIONS.items():
                for adjustment, note in zip(
                    (92, 96, 100, 104, 108), notes, strict=True
                ):
                    price = round(int(used) * factor * adjustment / 100000) * 10
                    writer.writerow(
                        [category, brand, model, storage, condition, title, note, price]
                    )


if __name__ == "__main__":
    generate()
