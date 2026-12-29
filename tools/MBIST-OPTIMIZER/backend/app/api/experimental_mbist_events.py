"""Experimental injected MBIST event API. Separate from the die-level occurrence report."""

from fastapi import APIRouter, HTTPException

from app.techniques.fault_risk.experimental_mbist_annotation import ExperimentalMbistAnnotationService
from app.techniques.fault_risk.experimental_mbist_loader import ExperimentalMbistDataError
from app.techniques.fault_risk.experimental_mbist_schemas import (
    ExperimentalMbistAnnotationReport,
    ExperimentalMbistReport,
)
from app.techniques.fault_risk.experimental_mbist_service import ExperimentalMbistService

router = APIRouter(prefix="/fault-risk", tags=["experimental-mbist-events"])

_service = ExperimentalMbistService()
_annotations = ExperimentalMbistAnnotationService(_service)


@router.get("/experimental-mbist-events", response_model=ExperimentalMbistReport)
def experimental_mbist_events() -> ExperimentalMbistReport:
    """Return the synthetic injected MBIST failure events."""
    try:
        return _service.build_report()
    except ExperimentalMbistDataError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/experimental-mbist-evidence", response_model=ExperimentalMbistAnnotationReport)
def experimental_mbist_evidence() -> ExperimentalMbistAnnotationReport:
    """Return Stage 3E trace lookups for the injected events. This does not simulate them."""
    try:
        return _annotations.build_report()
    except ExperimentalMbistDataError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
