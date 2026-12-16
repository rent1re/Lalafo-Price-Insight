from fastapi import APIRouter
from app.application.dto import EstimatePriceDTO
from ..dependencies import Cases
from ..schemas import EstimateInput, EstimateOutput

router = APIRouter()


# label is present only when the request has a price, so older clients see the same body.
@router.post("/estimate", response_model_exclude_none=True)
def estimate(data: EstimateInput, cases: Cases) -> EstimateOutput:
    return EstimateOutput.from_view(
        cases.estimate.quote(EstimatePriceDTO(**data.model_dump()))
    )
