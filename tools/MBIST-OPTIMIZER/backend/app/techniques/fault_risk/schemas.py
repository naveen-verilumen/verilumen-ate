"""Pydantic schemas and validation types for Technique 2 Stage 7B Phase 2.

Defines the contract for Process A occurrence estimation, hierarchical diagnostics,
conditional fault allocation, marginal Poisson-Gamma working model statistics,
and mandatory prototype disclosures.
"""

from typing import Literal
from pydantic import BaseModel, Field


class FaultRiskValidationError(Exception):
    """Raised when fault-risk input data fails validation checks."""


class ModelDisclosures(BaseModel):
    """Mandatory disclosures frozen in Stage 7B Phase 1.7 prototype contract."""

    synthetic_data: str = (
        "All occurrence estimates are derived from synthetic generator data and "
        "must not be interpreted as measured silicon defect levels or fab DPPM."
    )
    model_scope: str = (
        "Estimates apply exclusively to Process A (standard March-screened events "
        "under test condition 1). Retention/stress bake events (Process B) are excluded."
    )
    working_model: str = (
        "Estimates are produced under an empirical marginal Poisson-Gamma working "
        "model with Gamma(0.5, 50,000) prior. A full hierarchical model would "
        "widen credible intervals."
    )
    exposure_basis: str = (
        "Rates are normalized to reference-capacity equivalent memory tests "
        "(B_bar = 89,753.42 bits) across 76,080 simulated dies. Rates scale with memory size."
    )
    no_escape_claim: str = (
        "Occurrence estimates do not represent test quality, fault coverage, or "
        "escape rates. No March algorithm detection capabilities are incorporated."
    )


class DatasetDiagnosticsOUT01(BaseModel):
    """OUT-01: Dataset and Diagnostic Summary."""

    total_dies: int = Field(description="Total simulated dies in dataset (76,080)")
    affected_dies_march: int = Field(description="Distinct dies with >=1 standard March event")
    total_sram_memories: int = Field(description="Total SRAM instances tested (1,143)")
    hd_sram_memories: int = Field(description="High-density SRAM instances (541)")
    hc_sram_memories: int = Field(description="High-capacity SRAM instances (602)")
    rom_memories_excluded: int = Field(description="ROM instances excluded from test (57)")
    process_a_events: int = Field(description="Total Process A standard fail events (10,272)")
    process_b_events: int = Field(description="Total Process B retention/bake events (195)")

    die_level_mean_events: float = Field(description="Mean standard events per die across all dies")
    die_level_variance: float = Field(description="Variance of standard events per die across all dies")
    die_level_dispersion_ratio: float = Field(
        description="Dispersion index (variance / mean) across all 76,080 dies"
    )
    affected_die_mean_events: float = Field(
        description="Mean standard events per affected die"
    )
    affected_die_variance: float = Field(
        description="Variance of standard events per affected die"
    )
    subpopulation_dispersion_ratio: float = Field(
        description="Dispersion index among affected dies only"
    )

    wafer_level_mean_events: float = Field(
        default=42.80, description="Mean standard events per wafer across 240 wafers"
    )
    wafer_level_variance: float = Field(
        default=816.65, description="Variance of standard events per wafer across 240 wafers"
    )
    wafer_level_dispersion_ratio: float = Field(
        default=19.08, description="Dispersion index across 240 wafers"
    )

    lot_level_mean_events: float = Field(
        default=513.60, description="Mean standard events per lot across 20 lots"
    )
    lot_level_variance: float = Field(
        default=66668.90, description="Variance of standard events per lot across 20 lots"
    )
    lot_level_dispersion_ratio: float = Field(
        default=129.81, description="Dispersion index across 20 lots"
    )

    mean_reference_capacity_bits: float = Field(
        description="Reference SRAM capacity B_bar (89,753.42 bits)"
    )
    reference_exposure_hd: float = Field(
        description="Actual inventory-derived reference tests for HD SRAM (~56,280,650)"
    )
    reference_exposure_hc: float = Field(
        description="Actual inventory-derived reference tests for HC SRAM (~30,678,790)"
    )
    reference_exposure_total: float = Field(
        description="Total reference-capacity equivalent tests (86,959,440)"
    )
    frozen_reference_exposure_hd: float = Field(
        default=56280720.0, description="Frozen Phase 1.7 contract reference HD exposure"
    )
    frozen_reference_exposure_hc: float = Field(
        default=30678720.0, description="Frozen Phase 1.7 contract reference HC exposure"
    )
    frozen_reference_exposure_total: float = Field(
        default=86959440.0, description="Frozen Phase 1.7 contract reference Total exposure"
    )
    exposure_tolerance: float = Field(
        default=100.0, description="Maximum permitted tolerance between actual and frozen exposures"
    )
    hd_exposure_reconciled: bool = Field(
        default=True, description="True if |actual - frozen| <= exposure_tolerance for HD"
    )
    hc_exposure_reconciled: bool = Field(
        default=True, description="True if |actual - frozen| <= exposure_tolerance for HC"
    )
    exposure_unit_definition: str = (
        "Die-level reference-capacity equivalent memory tests at B_bar = 89,753.42 bits"
    )


class SubpopulationAllocation(BaseModel):
    """Allocation count and share within a subpopulation (HD, HC, or Total)."""

    count: int
    share_percent: float


class FaultAllocationItem(BaseModel):
    """Allocation of fail events for a single fault type across subpopulations."""

    fault_type: str
    hd: SubpopulationAllocation
    hc: SubpopulationAllocation
    total: SubpopulationAllocation


class FaultAllocationOUT02(BaseModel):
    """OUT-02: Conditional Fault Allocation Summary across 8 fault families."""

    total_events: int = Field(description="Total Process A events allocated (10,272)")
    hd_total_events: int = Field(description="Total HD events (6,638)")
    hc_total_events: int = Field(description="Total HC events (3,634)")
    allocations: list[FaultAllocationItem]


class RateStatistics(BaseModel):
    """Statistical estimates for occurrence rate lambda and DPPM."""

    rate_mean: float = Field(description="Posterior mean occurrence rate per reference test")
    rate_median: float = Field(description="Posterior median occurrence rate per reference test")
    rate_ci_lower_95: float = Field(description="Lower bound of two-sided 95% credible interval")
    rate_ci_upper_95: float = Field(description="Upper bound of two-sided 95% credible interval")
    rate_ucb_95: float = Field(description="One-sided 95% upper credible bound")

    dppm_mean: float = Field(description="Posterior mean in DPPM (10^6 * rate_mean)")
    dppm_median: float = Field(description="Posterior median in DPPM (10^6 * rate_median)")
    dppm_ci_lower_95: float = Field(description="Lower bound of two-sided 95% CI in DPPM")
    dppm_ci_upper_95: float = Field(description="Upper bound of two-sided 95% CI in DPPM")
    dppm_ucb_95: float = Field(description="One-sided 95% UCB in DPPM")


class OccurrenceEstimateItem(BaseModel):
    """Occurrence estimate for a single fault family and subpopulation (HD or HC)."""

    fault_type: str
    subpopulation: Literal["HD", "HC"]
    event_count: int
    exposure: float
    alpha_post: float
    beta_post: float
    stats: RateStatistics


class OccurrenceEstimatesOUT03(BaseModel):
    """OUT-03: Process A Occurrence Estimates under marginal Poisson-Gamma working model."""

    prior_alpha: float = 0.5
    prior_beta: float = 50000.0
    estimates: list[OccurrenceEstimateItem]


class ProcessAResult(BaseModel):
    """Complete output contract for Process A Occurrence Estimation Engine."""

    pipeline_status: Literal["success"] = "success"
    diagnostics_out01: DatasetDiagnosticsOUT01
    allocation_out02: FaultAllocationOUT02
    estimates_out03: OccurrenceEstimatesOUT03
    disclosures: ModelDisclosures = Field(default_factory=ModelDisclosures)


class ProcessBDisclosures(BaseModel):
    """Mandatory disclosures for Process B dynamic events frozen in Stage 7B Phase 1.7 contract."""

    model_scope: str = (
        "Process B represents a synthetic die-level dynamic-event process with at most one "
        "event per die. The normalized HD-memory rate is a descriptive allocation statistic, "
        "not an independent per-memory hazard."
    )
    synthetic_data: str = (
        "All occurrence data in this prototype is synthetic and generated by the project's "
        "data generator. These results are not measured silicon defect rates."
    )
    working_model: str = (
        "Estimates are produced under an empirical independent die-level Binomial "
        "likelihood working model with conjugate Beta(0.5, 0.5) prior and Beta posterior. "
        "The model assumes independent, common-probability Bernoulli trials for its posterior "
        "calculation and does not capture the generator's full heterogeneity or lot/wafer clustering."
    )
    no_silicon_claim: str = (
        "Process B metrics must not be interpreted as measured silicon DPPM or validated "
        "production failure probabilities."
    )
    no_hazard_claim: str = (
        "The normalized HD-memory rate is purely a secondary descriptive allocation rate, "
        "not an independent per-memory failure hazard."
    )


class BetaRateStatistics(BaseModel):
    """Statistical estimates for die-level failure probability p_B and events per million dies."""

    empirical_proportion: float = Field(description="Observed empirical proportion K_B / D (195 / 76,080)")
    events_per_million_dies: float = Field(
        description="Empirical events per million simulated dies (2,563.1)"
    )

    posterior_mean: float = Field(description="Posterior mean probability p_B")
    posterior_mean_per_million: float = Field(description="Posterior mean per million simulated dies")
    posterior_median: float = Field(description="Posterior median probability p_B")
    posterior_median_per_million: float = Field(
        description="Posterior median per million simulated dies"
    )

    ci_lower_95: float = Field(description="Two-sided 95% credible interval lower bound")
    ci_lower_95_per_million: float = Field(
        description="Two-sided 95% CI lower bound per million simulated dies"
    )
    ci_upper_95: float = Field(description="Two-sided 95% credible interval upper bound")
    ci_upper_95_per_million: float = Field(
        description="Two-sided 95% CI upper bound per million simulated dies"
    )

    ucb_95: float = Field(description="One-sided 95% upper credible bound")
    ucb_95_per_million: float = Field(
        description="One-sided 95% UCB per million simulated dies"
    )


class ProcessBDiagnosticsOUT04(BaseModel):
    """OUT-04: Process B synthetic die-level event proportion & Beta posterior estimates."""

    total_simulated_dies: int = Field(default=76080, description="Total dies evaluated (76,080)")
    dynamic_event_dies: int = Field(default=195, description="Dies with dynamic defect event (195)")
    max_events_per_die: int = Field(default=1, description="Maximum dynamic events per die (1)")
    prior_alpha: float = Field(default=0.5, description="Prior Beta alpha parameter (0.5)")
    prior_beta: float = Field(default=0.5, description="Prior Beta beta parameter (0.5)")
    posterior_alpha: float = Field(default=195.5, description="Posterior Beta alpha (0.5 + 195)")
    posterior_beta: float = Field(default=75885.5, description="Posterior Beta beta (0.5 + 76080 - 195)")
    stats: BetaRateStatistics
    primary_metric_label: str = (
        "Synthetic dataset dynamic-event proportion: 2,563.1 events per million simulated dies"
    )


class ProcessBFaultAllocationItem(BaseModel):
    """Categorical allocation item for a Process B fault family."""

    fault_type: str
    count: int
    share_percent: float


class ProcessBAllocationOUT05(BaseModel):
    """OUT-05: Process B DRDF/RDF categorical allocation."""

    total_events: int = Field(default=195, description="Total Process B events (195)")
    allocations: list[ProcessBFaultAllocationItem]
    drdf_count: int = Field(default=132, description="Observed DRDF events (132)")
    drdf_share_percent: float = Field(default=67.69, description="DRDF share (67.7%)")
    rdf_count: int = Field(default=63, description="Observed RDF events (63)")
    rdf_share_percent: float = Field(default=32.31, description="RDF share (32.3%)")
    allocation_note: str = (
        "Categorical allocation only; independent posterior rates are not modeled for DRDF/RDF sub-families."
    )


class ProcessBHDDescriptiveOUT06(BaseModel):
    """OUT-06: Process B normalized HD descriptive allocation rate."""

    hd_reference_exposure: float = Field(
        description="Normalized HD reference exposure (actual ~56,280,650, frozen reference 56,280,720)"
    )
    dynamic_event_count: int = Field(default=195, description="Total Process B events (195)")
    events_per_million_hd_ref_memories: float = Field(
        description="195 / E_HD * 1,000,000 (~3.465 events per million reference units)"
    )
    metric_label: str = "Secondary descriptive allocation rate only"
    description: str = (
        "Capacity-weighted descriptive allocation rate across HD bitcells. "
        "Does NOT represent independent per-memory failure opportunities and must NOT be combined with Process A rates."
    )


class ProcessBResult(BaseModel):
    """Complete output contract for Process B Occurrence Estimation Engine."""

    pipeline_status: Literal["success"] = "success"
    diagnostics_out04: ProcessBDiagnosticsOUT04
    allocation_out05: ProcessBAllocationOUT05
    secondary_hd_out06: ProcessBHDDescriptiveOUT06
    disclosures: ProcessBDisclosures = Field(default_factory=ProcessBDisclosures)


class ToyDetectionMatrixItem(BaseModel):
    """Detection performance for a single fault type across the 3 March algorithms on toy scope."""

    fault_type: str = Field(description="Fault model name (SAF, TF, RDF, DRDF, WDF, CFid)")
    mats_plus: str = Field(description="MATS+ detection outcome on toy scope")
    march_c_minus: str = Field(description="March C- detection outcome on toy scope")
    march_ss: str = Field(description="March SS detection outcome on toy scope")
    description: str = Field(description="Operational behavior and sensitization conditions")


class ArchitecturalBoundaryItem(BaseModel):
    """Comparison item between Stage 7A simulator boundaries and inventory reality."""

    feature: str
    toy_simulator_scope: str
    inventory_reality: str
    status: Literal["Supported", "Unsupported", "Unmodeled"]
    impact_summary: str


class ArchitecturalExposureLedger(BaseModel):
    """Architectural qualification ledger tracking 0 of 1,200 inventory qualification."""

    total_inventory_memories: int = Field(default=1200, description="Total inventory memories (1,143 SRAM, 57 ROM)")
    total_sram_memories: int = Field(default=1143, description="Total inventory SRAM memories")
    qualifying_inventory_memories: int = Field(
        default=0, description="Inventory memories qualifying for Stage 7A simulator"
    )
    qualifying_share_percent: float = Field(
        default=0.0, description="Percentage of inventory memories supported by simulator"
    )
    boundaries: list[ArchitecturalBoundaryItem]
    unmodeled_fault_classes: list[str] = Field(
        default_factory=lambda: ["ADF (675 events)", "CFin (888 events)"]
    )
    disclaimer: str = (
        "0 of 1,200 inventory memories meet Stage 7A toy simulator boundaries (N in {4, 8, 12, 16}, W=1, P=1). "
        "Simulator evidence does NOT provide full-scale inventory coverage or escape DPPM."
    )


class SimulatorScopeEvidence(BaseModel):
    """Section C: Independent Stage 7A simulator detection matrices and boundary ledger."""

    supported_memory_sizes: list[int] = Field(default_factory=lambda: [4, 8, 12, 16])
    supported_word_width_bits: int = Field(default=1)
    supported_ports: int = Field(default=1)
    supported_algorithms: list[str] = Field(default_factory=lambda: ["MATS+", "March C-", "March SS"])
    detection_matrix: list[ToyDetectionMatrixItem]
    architectural_ledger: ArchitecturalExposureLedger
    simulator_disclaimer: str = (
        "Stage 7A detection results are deterministic demonstrations on validated toy configurations. "
        "They are not evidence of full-scale inventory memory coverage."
    )


class ScopeBMandatoryDisclosures(BaseModel):
    """The five mandatory Stage 7B Phase 1.7 UI disclosures."""

    dataset_disclosure: str = (
        "All occurrence data in this prototype is synthetic and generated by the project's "
        "data generator. These results are not measured silicon defect rates."
    )
    process_a_disclosure: str = (
        "Process A estimates use a marginal Poisson working model. Lot, wafer, and spatial "
        "clustering are not fully represented in the posterior uncertainty."
    )
    process_b_disclosure: str = (
        "Process B represents a synthetic die-level dynamic-event process with at most one "
        "event per die. The normalized HD-memory rate is a descriptive allocation statistic, "
        "not an independent per-memory hazard."
    )
    simulator_disclosure: str = (
        "Stage 7A detection results are deterministic demonstrations on validated toy configurations. "
        "They are not evidence of full-scale inventory memory coverage."
    )
    risk_disclosure: str = (
        "This prototype does not calculate measured silicon DPPM or inventory-level algorithm escape DPPM."
    )


class ScopeBDashboardResponse(BaseModel):
    """Complete Scope B Occurrence Dashboard payload combining 3 strictly segregated sections."""

    pipeline_status: Literal["success"] = "success"
    process_a: ProcessAResult
    process_b: ProcessBResult
    simulator_scope: SimulatorScopeEvidence
    disclosures: ScopeBMandatoryDisclosures = Field(default_factory=ScopeBMandatoryDisclosures)

