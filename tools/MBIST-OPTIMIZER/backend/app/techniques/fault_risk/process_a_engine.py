"""Process A Occurrence Estimation Engine for Technique 2 Stage 7B.

Implements the marginal Poisson-Gamma working model for Process A fail events,
evaluating hierarchical diagnostics (OUT-01), conditional fault allocation (OUT-02),
and posterior occurrence rate statistics (OUT-03).
"""

import scipy.stats as stats
import pandas as pd

from app.techniques.fault_risk.data_loader import FaultRiskDatasetBundle
from app.techniques.fault_risk.schemas import (
    DatasetDiagnosticsOUT01,
    FaultAllocationItem,
    FaultAllocationOUT02,
    ModelDisclosures,
    OccurrenceEstimateItem,
    OccurrenceEstimatesOUT03,
    ProcessAResult,
    RateStatistics,
    SubpopulationAllocation,
)

FAULT_FAMILIES = ["SAF", "TF", "CFid", "RDF", "CFin", "ADF", "DRDF", "WDF"]


# Frozen reference exposures from Phase 1.7 contract and tolerance
FROZEN_REFERENCE_EXPOSURE_HD = 56280720.0
FROZEN_REFERENCE_EXPOSURE_HC = 30678720.0
FROZEN_REFERENCE_EXPOSURE_TOTAL = 86959440.0
EXPOSURE_TOLERANCE = 100.0


def compute_exposures(bundle: FaultRiskDatasetBundle) -> tuple[float, float, float, float]:
    """Compute reference capacity B_bar and actual inventory-derived exposures E_HD, E_HC, E_total.

    Returns:
        (b_bar, actual_exposure_hd, actual_exposure_hc, actual_exposure_total)
    """
    sram = bundle.sram_memories
    total_bits_sram = float(sram["total_bits"].sum())
    b_bar = total_bits_sram / len(sram)

    d_dies = len(bundle.dies)
    hd_bits = float(sram[sram["bitcell"] == "HD"]["total_bits"].sum())
    hc_bits = float(sram[sram["bitcell"] == "HC"]["total_bits"].sum())

    actual_exposure_hd = d_dies * (hd_bits / b_bar)
    actual_exposure_hc = d_dies * (hc_bits / b_bar)
    actual_exposure_total = d_dies * (total_bits_sram / b_bar)

    return b_bar, float(actual_exposure_hd), float(actual_exposure_hc), float(actual_exposure_total)


def reconcile_exposures(bundle: FaultRiskDatasetBundle) -> dict[str, float | bool]:
    """Reconcile actual inventory-derived exposures against frozen reference values."""
    b_bar, actual_hd, actual_hc, actual_tot = compute_exposures(bundle)
    hd_diff = abs(actual_hd - FROZEN_REFERENCE_EXPOSURE_HD)
    hc_diff = abs(actual_hc - FROZEN_REFERENCE_EXPOSURE_HC)
    tot_diff = abs(actual_tot - FROZEN_REFERENCE_EXPOSURE_TOTAL)

    return {
        "mean_capacity_bits": b_bar,
        "actual_exposure_hd": actual_hd,
        "frozen_exposure_hd": FROZEN_REFERENCE_EXPOSURE_HD,
        "diff_hd": actual_hd - FROZEN_REFERENCE_EXPOSURE_HD,
        "abs_diff_hd": hd_diff,
        "actual_exposure_hc": actual_hc,
        "frozen_exposure_hc": FROZEN_REFERENCE_EXPOSURE_HC,
        "diff_hc": actual_hc - FROZEN_REFERENCE_EXPOSURE_HC,
        "abs_diff_hc": hc_diff,
        "actual_exposure_total": actual_tot,
        "frozen_exposure_total": FROZEN_REFERENCE_EXPOSURE_TOTAL,
        "diff_total": actual_tot - FROZEN_REFERENCE_EXPOSURE_TOTAL,
        "tolerance": EXPOSURE_TOLERANCE,
        "hd_within_tolerance": hd_diff <= EXPOSURE_TOLERANCE,
        "hc_within_tolerance": hc_diff <= EXPOSURE_TOLERANCE,
        "total_within_tolerance": tot_diff <= EXPOSURE_TOLERANCE,
    }


def compute_diagnostics_out01(bundle: FaultRiskDatasetBundle) -> DatasetDiagnosticsOUT01:
    """Compute OUT-01 hierarchical diagnostics from dataset bundle."""
    dies = bundle.dies
    mems = bundle.memories
    sram = bundle.sram_memories
    proc_a = bundle.process_a_events
    proc_b = bundle.process_b_events

    b_bar, e_hd, e_hc, e_total = compute_exposures(bundle)

    # Die-level standard events
    k_march = dies["march_failing_mems"]
    die_mean = float(k_march.mean())
    die_var = float(k_march.var(ddof=1))
    die_dispersion = die_var / die_mean if die_mean > 0 else 0.0

    # Affected dies
    affected_mask = k_march > 0
    k_affected = k_march[affected_mask]
    n_affected = int(affected_mask.sum())
    aff_mean = float(k_affected.mean()) if n_affected > 0 else 0.0
    aff_var = float(k_affected.var(ddof=1)) if n_affected > 1 else 0.0
    aff_dispersion = aff_var / aff_mean if aff_mean > 0 else 0.0

    # Wafer-level diagnostics (240 wafers)
    wafer_totals = dies.groupby("wafer_id")["march_failing_mems"].sum()
    wf_mean = float(wafer_totals.mean())
    wf_var = float(wafer_totals.var(ddof=1))
    wf_dispersion = wf_var / wf_mean if wf_mean > 0 else 0.0

    # Lot-level diagnostics (20 lots)
    lot_totals = dies.groupby("lot_id")["march_failing_mems"].sum()
    lt_mean = float(lot_totals.mean())
    lt_var = float(lot_totals.var(ddof=1))
    lt_dispersion = lt_var / lt_mean if lt_mean > 0 else 0.0

    rom_count = int((mems["mem_type"] == "ROM").sum())
    hd_sram_count = int((sram["bitcell"] == "HD").sum())
    hc_sram_count = int((sram["bitcell"] == "HC").sum())

    hd_diff = abs(e_hd - FROZEN_REFERENCE_EXPOSURE_HD)
    hc_diff = abs(e_hc - FROZEN_REFERENCE_EXPOSURE_HC)

    return DatasetDiagnosticsOUT01(
        total_dies=len(dies),
        affected_dies_march=n_affected,
        total_sram_memories=len(sram),
        hd_sram_memories=hd_sram_count,
        hc_sram_memories=hc_sram_count,
        rom_memories_excluded=rom_count,
        process_a_events=len(proc_a),
        process_b_events=len(proc_b),
        die_level_mean_events=die_mean,
        die_level_variance=die_var,
        die_level_dispersion_ratio=die_dispersion,
        affected_die_mean_events=aff_mean,
        affected_die_variance=aff_var,
        subpopulation_dispersion_ratio=aff_dispersion,
        wafer_level_mean_events=wf_mean,
        wafer_level_variance=wf_var,
        wafer_level_dispersion_ratio=wf_dispersion,
        lot_level_mean_events=lt_mean,
        lot_level_variance=lt_var,
        lot_level_dispersion_ratio=lt_dispersion,
        mean_reference_capacity_bits=b_bar,
        reference_exposure_hd=e_hd,
        reference_exposure_hc=e_hc,
        reference_exposure_total=e_total,
        frozen_reference_exposure_hd=FROZEN_REFERENCE_EXPOSURE_HD,
        frozen_reference_exposure_hc=FROZEN_REFERENCE_EXPOSURE_HC,
        frozen_reference_exposure_total=FROZEN_REFERENCE_EXPOSURE_TOTAL,
        exposure_tolerance=EXPOSURE_TOLERANCE,
        hd_exposure_reconciled=hd_diff <= EXPOSURE_TOLERANCE,
        hc_exposure_reconciled=hc_diff <= EXPOSURE_TOLERANCE,
    )


def compute_allocation_out02(bundle: FaultRiskDatasetBundle) -> FaultAllocationOUT02:
    """Compute OUT-02 conditional fault allocation across HD and HC bitcells."""
    proc_a = bundle.process_a_events
    total_events = len(proc_a)

    hd_events = proc_a[proc_a["bitcell"] == "HD"]
    hc_events = proc_a[proc_a["bitcell"] == "HC"]
    hd_total = len(hd_events)
    hc_total = len(hc_events)

    allocations: list[FaultAllocationItem] = []

    for ft in FAULT_FAMILIES:
        hd_count = int((hd_events["fault_type"] == ft).sum())
        hc_count = int((hc_events["fault_type"] == ft).sum())
        tot_count = hd_count + hc_count

        hd_share = (hd_count / hd_total * 100.0) if hd_total > 0 else 0.0
        hc_share = (hc_count / hc_total * 100.0) if hc_total > 0 else 0.0
        tot_share = (tot_count / total_events * 100.0) if total_events > 0 else 0.0

        allocations.append(
            FaultAllocationItem(
                fault_type=ft,
                hd=SubpopulationAllocation(count=hd_count, share_percent=round(hd_share, 4)),
                hc=SubpopulationAllocation(count=hc_count, share_percent=round(hc_share, 4)),
                total=SubpopulationAllocation(count=tot_count, share_percent=round(tot_share, 4)),
            )
        )

    return FaultAllocationOUT02(
        total_events=total_events,
        hd_total_events=hd_total,
        hc_total_events=hc_total,
        allocations=allocations,
    )


def compute_rate_statistics(
    count: int,
    exposure: float,
    prior_alpha: float = 0.5,
    prior_beta: float = 50000.0,
) -> tuple[float, float, RateStatistics]:
    """Compute marginal Poisson-Gamma posterior parameters and rate statistics.

    Returns:
        (alpha_post, beta_post, RateStatistics)
    """
    alpha_post = prior_alpha + count
    beta_post = prior_beta + exposure
    scale = 1.0 / beta_post

    rate_mean = alpha_post / beta_post
    rate_median = float(stats.gamma.ppf(0.5, a=alpha_post, scale=scale))
    rate_ci_lower = float(stats.gamma.ppf(0.025, a=alpha_post, scale=scale))
    rate_ci_upper = float(stats.gamma.ppf(0.975, a=alpha_post, scale=scale))
    rate_ucb = float(stats.gamma.ppf(0.95, a=alpha_post, scale=scale))

    stat = RateStatistics(
        rate_mean=rate_mean,
        rate_median=rate_median,
        rate_ci_lower_95=rate_ci_lower,
        rate_ci_upper_95=rate_ci_upper,
        rate_ucb_95=rate_ucb,
        dppm_mean=rate_mean * 1e6,
        dppm_median=rate_median * 1e6,
        dppm_ci_lower_95=rate_ci_lower * 1e6,
        dppm_ci_upper_95=rate_ci_upper * 1e6,
        dppm_ucb_95=rate_ucb * 1e6,
    )
    return alpha_post, beta_post, stat


def compute_estimates_out03(
    bundle: FaultRiskDatasetBundle,
    prior_alpha: float = 0.5,
    prior_beta: float = 50000.0,
) -> OccurrenceEstimatesOUT03:
    """Compute OUT-03 marginal Poisson-Gamma occurrence estimates for HD and HC subpopulations."""
    _, e_hd, e_hc, _ = compute_exposures(bundle)
    proc_a = bundle.process_a_events

    hd_events = proc_a[proc_a["bitcell"] == "HD"]
    hc_events = proc_a[proc_a["bitcell"] == "HC"]

    estimates: list[OccurrenceEstimateItem] = []

    for ft in FAULT_FAMILIES:
        k_hd = int((hd_events["fault_type"] == ft).sum())
        k_hc = int((hc_events["fault_type"] == ft).sum())

        # HD estimate
        a_hd, b_hd, stats_hd = compute_rate_statistics(k_hd, e_hd, prior_alpha, prior_beta)
        estimates.append(
            OccurrenceEstimateItem(
                fault_type=ft,
                subpopulation="HD",
                event_count=k_hd,
                exposure=e_hd,
                alpha_post=a_hd,
                beta_post=b_hd,
                stats=stats_hd,
            )
        )

        # HC estimate
        a_hc, b_hc, stats_hc = compute_rate_statistics(k_hc, e_hc, prior_alpha, prior_beta)
        estimates.append(
            OccurrenceEstimateItem(
                fault_type=ft,
                subpopulation="HC",
                event_count=k_hc,
                exposure=e_hc,
                alpha_post=a_hc,
                beta_post=b_hc,
                stats=stats_hc,
            )
        )

    return OccurrenceEstimatesOUT03(
        prior_alpha=prior_alpha,
        prior_beta=prior_beta,
        estimates=estimates,
    )


def evaluate_process_a(
    bundle: FaultRiskDatasetBundle,
    prior_alpha: float = 0.5,
    prior_beta: float = 50000.0,
) -> ProcessAResult:
    """Execute complete Process A evaluation pipeline and return structured result."""
    diagnostics = compute_diagnostics_out01(bundle)
    allocation = compute_allocation_out02(bundle)
    estimates = compute_estimates_out03(bundle, prior_alpha=prior_alpha, prior_beta=prior_beta)
    disclosures = ModelDisclosures()

    return ProcessAResult(
        pipeline_status="success",
        diagnostics_out01=diagnostics,
        allocation_out02=allocation,
        estimates_out03=estimates,
        disclosures=disclosures,
    )
