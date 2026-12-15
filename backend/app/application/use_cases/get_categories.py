from app.application.ports import CategoryRepository


class GetCategories:
    def __init__(self, repo: CategoryRepository):
        self.repo = repo

    def execute(self) -> list[str]:
        return self.repo.list()
