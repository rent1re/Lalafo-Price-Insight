from app.application.ports import CategoryRepository


class StaticCategories(CategoryRepository):
    def list(self) -> list[str]:
        return ["Смартфоны", "Ноутбуки", "Наушники"]
