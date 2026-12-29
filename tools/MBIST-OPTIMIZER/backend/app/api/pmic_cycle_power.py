"""Phase 5 — Additive, Opt-In API Router for Cycle-Level Power Analysis.

Exposes POST /api/scheduling/pmic/cycle-power/analyze without modifying any
existing scheduling endpoints, response schemas, or optimization behavior.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.core.errors import SchedulingError
from app.schemas.pmic_cycle_analysis import (
    CyclePowerAnalysisRequest,
    CyclePowerAnalysisResponse,
)
from app.services.cycle_power_service import run_opt_in_cycle_power_analysis

router = APIRouter(
    prefix="/scheduling/pmic/cycle-power",
    tags=["pmic-cycle-power"],
)


@router.post("/analyze", response_model=CyclePowerAnalysisResponse)
def analyze_pmic_cycle_power(
    body: CyclePowerAnalysisRequest,
) -> CyclePowerAnalysisResponse:
    """Run opt-in post-hoc cycle-level power analysis alongside an existing PMIC schedule."""
    try:
        return run_opt_in_cycle_power_analysis(body)
    except SchedulingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
