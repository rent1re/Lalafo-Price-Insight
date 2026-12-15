from fastapi import APIRouter
from app.application.dto import EstimatePriceDTO, PriceEstimate
from ..dependencies import Cases
from ..schemas import EstimateInput

router = APIRouter()


@router.post("/estimate")
def estimate(data: EstimateInput, cases: Cases) -> PriceEstimate:
    return cases.estimate.execute(EstimatePriceDTO(**data.model_dump()))
