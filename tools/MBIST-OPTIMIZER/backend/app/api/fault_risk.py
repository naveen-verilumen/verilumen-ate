"""REST API router for Technique 2 Stage 7B: Scope B Fault Risk & Occurrence Dashboard.

Exposes endpoints for Process A (standard March events), Process B (retention/bake events),
Stage 7A simulator evidence, and the consolidated Scope B offline dashboard.

In strict accordance with the Stage 7B Phase 1.7 contract:
- Zero combined posterior rates (OUT-08 banned).
- Zero escape DPPM calculations (PROHIB-01 through PROHIB-03).
- Strict separation of Process A, Process B, and Stage 7A simulator evidence.
- All five mandatory disclosures delivered with each response.
"""

from fastapi import APIRouter, Depends, Query

from app.core.config import settings
from app.techniques.fault_risk.occurrence_service import ProcessAOccurrenceService
from app.techniques.fault_risk.schemas import (
    ProcessAResult,
    ProcessBResult,
    ScopeBDashboardResponse,
    SimulatorScopeEvidence,
)

router = APIRouter(prefix="/fault-risk", tags=["fault-risk"])

_service = ProcessAOccurrenceService(settings.data_dir)


def get_occurrence_service() -> ProcessAOccurrenceService:
    """Dependency provider returning singleton occurrence service."""
    return _service


@router.get("/process-a", response_model=ProcessAResult)
def get_process_a(
    prior_alpha: float = Query(0.5, ge=0.0001, description="Prior Gamma alpha parameter"),
    prior_beta: float = Query(50000.0, ge=0.0001, description="Prior Gamma beta parameter"),
    service: ProcessAOccurrenceService = Depends(get_occurrence_service),
) -> ProcessAResult:
    """Retrieve Process A standard March-screened occurrence estimates and diagnostics."""
    return service.run_process_a(prior_alpha=prior_alpha, prior_beta=prior_beta)


@router.get("/process-b", response_model=ProcessBResult)
def get_process_b(
    prior_alpha: float = Query(0.5, ge=0.0001, description="Prior Beta alpha parameter"),
    prior_beta: float = Query(0.5, ge=0.0001, description="Prior Beta beta parameter"),
    service: ProcessAOccurrenceService = Depends(get_occurrence_service),
) -> ProcessBResult:
    """Retrieve Process B dynamic retention/stress-bake event statistics and categorical allocation."""
    return service.run_process_b(prior_alpha=prior_alpha, prior_beta=prior_beta)


@router.get("/simulator-scope", response_model=SimulatorScopeEvidence)
def get_simulator_scope(
    service: ProcessAOccurrenceService = Depends(get_occurrence_service),
) -> SimulatorScopeEvidence:
    """Retrieve Stage 7A toy simulator detection truth tables and architectural exposure ledger."""
    return service.get_simulator_scope()


@router.get("/dashboard", response_model=ScopeBDashboardResponse)
def get_dashboard(
    process_a_prior_alpha: float = Query(0.5, ge=0.0001, description="Process A Prior Gamma alpha"),
    process_a_prior_beta: float = Query(50000.0, ge=0.0001, description="Process A Prior Gamma beta"),
    process_b_prior_alpha: float = Query(0.5, ge=0.0001, description="Process B Prior Beta alpha"),
    process_b_prior_beta: float = Query(0.5, ge=0.0001, description="Process B Prior Beta beta"),
    service: ProcessAOccurrenceService = Depends(get_occurrence_service),
) -> ScopeBDashboardResponse:
    """Retrieve consolidated Scope B Occurrence Dashboard payload with 3 strictly segregated sections."""
    return service.get_dashboard(
        process_a_prior_alpha=process_a_prior_alpha,
        process_a_prior_beta=process_a_prior_beta,
        process_b_prior_alpha=process_b_prior_alpha,
        process_b_prior_beta=process_b_prior_beta,
    )
