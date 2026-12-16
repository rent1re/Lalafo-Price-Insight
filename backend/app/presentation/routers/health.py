from fastapi import APIRouter
from ..dependencies import Cases

router = APIRouter()


@router.get("/health")
def health(cases: Cases) -> dict[str, str]:
    # data_source lets the UI say whether estimates come from real listings or demo data.
    return {"status": "ok", "data_source": cases.estimate.data_source.value}
