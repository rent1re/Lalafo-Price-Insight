from fastapi import APIRouter
from ..dependencies import Cases

router = APIRouter()


@router.get("/categories")
def categories(cases: Cases) -> list[str]:
    return cases.categories.execute()
