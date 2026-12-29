"""Service layer orchestrating Process A occurrence estimation.

Coordinates data loading, validation, and statistical evaluation for Process A
under the frozen Stage 7B Phase 1.7 contract.
"""

from pathlib import Path
from typing import Optional, Union

from app.core.config import settings
from app.techniques.fault_risk.data_loader import (
    FaultRiskDataLoader,
    FaultRiskDatasetBundle,
)
from app.techniques.fault_risk.process_a_engine import (
    compute_allocation_out02,
    compute_diagnostics_out01,
    compute_estimates_out03,
    evaluate_process_a,
)
from app.techniques.fault_risk.process_b_engine import (
    compute_allocation_out05,
    compute_diagnostics_out04,
    compute_secondary_hd_out06,
    evaluate_process_b,
)
from app.techniques.fault_risk.schemas import (
    DatasetDiagnosticsOUT01,
    FaultAllocationOUT02,
    OccurrenceEstimatesOUT03,
    ProcessAResult,
    ProcessBAllocationOUT05,
    ProcessBDiagnosticsOUT04,
    ProcessBHDDescriptiveOUT06,
    ProcessBResult,
    ScopeBDashboardResponse,
    ScopeBMandatoryDisclosures,
    SimulatorScopeEvidence,
)
from app.techniques.fault_risk.toy_simulator_bridge import get_simulator_scope_evidence


class ProcessAOccurrenceService:
    """Orchestrates Process A occurrence estimation and diagnostics."""

    def __init__(self, data_dir: Optional[Union[str, Path]] = None) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else Path(settings.data_dir)
        self._loader = FaultRiskDataLoader(self.data_dir)
        self._bundle: Optional[FaultRiskDatasetBundle] = None

    def get_bundle(self) -> FaultRiskDatasetBundle:
        """Retrieve or lazily load the validated dataset bundle."""
        if self._bundle is None:
            self._bundle = self._loader.load_data()
        return self._bundle

    def run_process_a(
        self,
        prior_alpha: float = 0.5,
        prior_beta: float = 50000.0,
    ) -> ProcessAResult:
        """Execute full Process A pipeline and return validated result."""
        bundle = self.get_bundle()
        return evaluate_process_a(bundle, prior_alpha=prior_alpha, prior_beta=prior_beta)

    def get_diagnostics(self) -> DatasetDiagnosticsOUT01:
        """Retrieve OUT-01 hierarchical diagnostics."""
        bundle = self.get_bundle()
        return compute_diagnostics_out01(bundle)

    def get_allocation(self) -> FaultAllocationOUT02:
        """Retrieve OUT-02 conditional fault allocation."""
        bundle = self.get_bundle()
        return compute_allocation_out02(bundle)

    def get_estimates(
        self,
        prior_alpha: float = 0.5,
        prior_beta: float = 50000.0,
    ) -> OccurrenceEstimatesOUT03:
        """Retrieve OUT-03 marginal Poisson-Gamma occurrence estimates."""
        bundle = self.get_bundle()
        return compute_estimates_out03(bundle, prior_alpha=prior_alpha, prior_beta=prior_beta)

    def run_process_b(
        self,
        prior_alpha: float = 0.5,
        prior_beta: float = 0.5,
    ) -> ProcessBResult:
        """Execute full Process B pipeline and return validated result."""
        bundle = self.get_bundle()
        return evaluate_process_b(bundle, prior_alpha=prior_alpha, prior_beta=prior_beta)

    def get_process_b_diagnostics(
        self,
        prior_alpha: float = 0.5,
        prior_beta: float = 0.5,
    ) -> ProcessBDiagnosticsOUT04:
        """Retrieve OUT-04 Process B die-level diagnostics and Beta posterior."""
        bundle = self.get_bundle()
        return compute_diagnostics_out04(bundle, prior_alpha=prior_alpha, prior_beta=prior_beta)

    def get_process_b_allocation(self) -> ProcessBAllocationOUT05:
        """Retrieve OUT-05 Process B DRDF/RDF categorical allocation."""
        bundle = self.get_bundle()
        return compute_allocation_out05(bundle)

    def get_process_b_secondary_hd(
        self,
        use_frozen_exposure: bool = False,
    ) -> ProcessBHDDescriptiveOUT06:
        """Retrieve OUT-06 Process B secondary normalized HD allocation rate."""
        bundle = self.get_bundle()
        return compute_secondary_hd_out06(bundle, use_frozen_exposure=use_frozen_exposure)

    def get_simulator_scope(self) -> SimulatorScopeEvidence:
        """Retrieve Section C Stage 7A simulator evidence and qualification boundaries."""
        return get_simulator_scope_evidence()

    def get_dashboard(
        self,
        process_a_prior_alpha: float = 0.5,
        process_a_prior_beta: float = 50000.0,
        process_b_prior_alpha: float = 0.5,
        process_b_prior_beta: float = 0.5,
    ) -> ScopeBDashboardResponse:
        """Assemble the complete Scope B dashboard response with strictly segregated sections."""
        res_a = self.run_process_a(prior_alpha=process_a_prior_alpha, prior_beta=process_a_prior_beta)
        res_b = self.run_process_b(prior_alpha=process_b_prior_alpha, prior_beta=process_b_prior_beta)
        sim_scope = self.get_simulator_scope()
        return ScopeBDashboardResponse(
            pipeline_status="success",
            process_a=res_a,
            process_b=res_b,
            simulator_scope=sim_scope,
            disclosures=ScopeBMandatoryDisclosures(),
        )

