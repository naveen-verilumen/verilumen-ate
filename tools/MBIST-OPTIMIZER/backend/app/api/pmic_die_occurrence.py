"""PMIC die-level occurrence API. Separate from the synthetic inventory occurrence engines."""

from fastapi import APIRouter, HTTPException

from app.techniques.fault_risk.pmic_die_loader import PmicDieDataError
from app.techniques.fault_risk.pmic_die_schemas import MbistFailureReport
from app.techniques.fault_risk.pmic_die_service import PmicDieOccurrenceService

router = APIRouter(prefix="/fault-risk", tags=["pmic-die-occurrence"])

_service = PmicDieOccurrenceService()


@router.get("/pmic-dies", response_model=MbistFailureReport)
def pmic_die_occurrence() -> MbistFailureReport:
    """Return the dies whose MBIST fail flag is set."""
    try:
        return _service.build_report()
    except PmicDieDataError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
