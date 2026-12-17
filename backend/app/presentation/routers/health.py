from dataclasses import asdict
from fastapi import APIRouter
from ..dependencies import Cases

router = APIRouter()


@router.get("/health")
def health(cases: Cases) -> dict[str, str | dict[str, bool]]:
    # data_source lets the UI say whether estimates come from real listings or demo data;
    # features says which switchable parts are on, so the UI never offers a dead one.
    return {
        "status": "ok",
        "data_source": cases.estimate.data_source.value,
        "features": asdict(cases.features),
    }
