from app.application.ports import CategoryRepository


class StaticCategories(CategoryRepository):
    def list(self) -> list[str]:
        # Must match CATEGORIES in ml/validate_dataset.py. Phones first: they have the most data.
        return [
            "Смартфоны",
            "Ноутбуки",
            "Наушники",
            "Планшеты",
            "Смарт-часы",
            "Игровые приставки",
            "Шины",
            "Велосипеды",
            "Детские коляски",
        ]
