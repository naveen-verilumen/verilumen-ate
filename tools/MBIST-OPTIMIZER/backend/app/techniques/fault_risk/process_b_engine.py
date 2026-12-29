"""Process B Occurrence Estimation Engine for Technique 2 Stage 7B.

Implements the independent die-level Binomial likelihood with conjugate Beta prior
and Beta posterior for Process B retention/stress bake dynamic events, evaluating
die-level diagnostics (OUT-04), DRDF/RDF categorical fault allocation (OUT-05),
and secondary normalized HD descriptive allocation rate (OUT-06).
"""

import scipy.stats as stats
import pandas as pd

from app.techniques.fault_risk.data_loader import FaultRiskDatasetBundle
from app.techniques.fault_risk.process_a_engine import (
    FROZEN_REFERENCE_EXPOSURE_HD,
    compute_exposures,
)
from app.techniques.fault_risk.schemas import (
    BetaRateStatistics,
    ProcessBAllocationOUT05,
    ProcessBDiagnosticsOUT04,
    ProcessBDisclosures,
    ProcessBFaultAllocationItem,
    ProcessBHDDescriptiveOUT06,
    ProcessBResult,
)


def compute_beta_posterior_statistics(
    count: int = 195,
    total_dies: int = 76080,
    prior_alpha: float = 0.5,
    prior_beta: float = 0.5,
) -> tuple[float, float, BetaRateStatistics]:
    """Compute conjugate Beta posterior parameters and rate statistics for Process B.

    Likelihood: K_B ~ Binomial(D, p_B)
    Prior: p_B ~ Beta(prior_alpha, prior_beta)
    Posterior: p_B | K_B ~ Beta(prior_alpha + count, prior_beta + total_dies - count)

    Returns:
        (posterior_alpha, posterior_beta, BetaRateStatistics)
    """
    alpha_post = prior_alpha + count
    beta_post = prior_beta + (total_dies - count)

    empirical_prop = count / total_dies
    events_per_million = round(empirical_prop * 1e6, 1)  # 2,563.1

    post_mean = alpha_post / (alpha_post + beta_post)
    post_median = float(stats.beta.ppf(0.5, a=alpha_post, b=beta_post))
    ci_lower = float(stats.beta.ppf(0.025, a=alpha_post, b=beta_post))
    ci_upper = float(stats.beta.ppf(0.975, a=alpha_post, b=beta_post))
    ucb_95 = float(stats.beta.ppf(0.95, a=alpha_post, b=beta_post))

    stat = BetaRateStatistics(
        empirical_proportion=empirical_prop,
        events_per_million_dies=events_per_million,
        posterior_mean=post_mean,
        posterior_mean_per_million=post_mean * 1e6,
        posterior_median=post_median,
        posterior_median_per_million=post_median * 1e6,
        ci_lower_95=ci_lower,
        ci_lower_95_per_million=ci_lower * 1e6,
        ci_upper_95=ci_upper,
        ci_upper_95_per_million=ci_upper * 1e6,
        ucb_95=ucb_95,
        ucb_95_per_million=ucb_95 * 1e6,
    )
    return alpha_post, beta_post, stat


def compute_diagnostics_out04(
    bundle: FaultRiskDatasetBundle,
    prior_alpha: float = 0.5,
    prior_beta: float = 0.5,
) -> ProcessBDiagnosticsOUT04:
    """Compute OUT-04 Process B die-level proportion and Beta posterior estimates."""
    total_dies = len(bundle.dies)
    proc_b = bundle.process_b_events
    dynamic_event_dies = len(proc_b)

    # Check maximum events per die
    counts_per_die = proc_b["die_id"].value_counts()
    max_events = int(counts_per_die.max()) if len(counts_per_die) > 0 else 0

    alpha_post, beta_post, stat = compute_beta_posterior_statistics(
        count=dynamic_event_dies,
        total_dies=total_dies,
        prior_alpha=prior_alpha,
        prior_beta=prior_beta,
    )

    return ProcessBDiagnosticsOUT04(
        total_simulated_dies=total_dies,
        dynamic_event_dies=dynamic_event_dies,
        max_events_per_die=max_events,
        prior_alpha=prior_alpha,
        prior_beta=prior_beta,
        posterior_alpha=alpha_post,
        posterior_beta=beta_post,
        stats=stat,
    )


def compute_allocation_out05(bundle: FaultRiskDatasetBundle) -> ProcessBAllocationOUT05:
    """Compute OUT-05 Process B DRDF/RDF categorical allocation."""
    proc_b = bundle.process_b_events
    total_events = len(proc_b)

    drdf_count = int((proc_b["fault_type"] == "DRDF").sum())
    rdf_count = int((proc_b["fault_type"] == "RDF").sum())

    drdf_share = (drdf_count / total_events * 100.0) if total_events > 0 else 0.0
    rdf_share = (rdf_count / total_events * 100.0) if total_events > 0 else 0.0

    allocations = [
        ProcessBFaultAllocationItem(
            fault_type="DRDF",
            count=drdf_count,
            share_percent=round(drdf_share, 2),
        ),
        ProcessBFaultAllocationItem(
            fault_type="RDF",
            count=rdf_count,
            share_percent=round(rdf_share, 2),
        ),
    ]

    return ProcessBAllocationOUT05(
        total_events=total_events,
        allocations=allocations,
        drdf_count=drdf_count,
        drdf_share_percent=round(drdf_share, 2),
        rdf_count=rdf_count,
        rdf_share_percent=round(rdf_share, 2),
    )


def compute_secondary_hd_out06(
    bundle: FaultRiskDatasetBundle,
    use_frozen_exposure: bool = False,
) -> ProcessBHDDescriptiveOUT06:
    """Compute OUT-06 secondary normalized HD descriptive allocation rate.

    195 events / E_HD * 1,000,000 ~ 3.465 events per million normalized HD reference units.
    """
    _, actual_e_hd, _, _ = compute_exposures(bundle)
    e_hd = FROZEN_REFERENCE_EXPOSURE_HD if use_frozen_exposure else actual_e_hd

    dynamic_count = len(bundle.process_b_events)
    rate_per_million = (dynamic_count / e_hd) * 1e6

    return ProcessBHDDescriptiveOUT06(
        hd_reference_exposure=e_hd,
        dynamic_event_count=dynamic_count,
        events_per_million_hd_ref_memories=round(rate_per_million, 3),
    )


def evaluate_process_b(
    bundle: FaultRiskDatasetBundle,
    prior_alpha: float = 0.5,
    prior_beta: float = 0.5,
) -> ProcessBResult:
    """Execute complete Process B evaluation pipeline and return structured result."""
    diagnostics = compute_diagnostics_out04(
        bundle, prior_alpha=prior_alpha, prior_beta=prior_beta
    )
    allocation = compute_allocation_out05(bundle)
    secondary_hd = compute_secondary_hd_out06(bundle)
    disclosures = ProcessBDisclosures()

    return ProcessBResult(
        pipeline_status="success",
        diagnostics_out04=diagnostics,
        allocation_out05=allocation,
        secondary_hd_out06=secondary_hd,
        disclosures=disclosures,
    )
