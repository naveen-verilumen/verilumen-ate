"""Unit tests for Process B Occurrence Estimation Engine in Technique 2 Stage 7B Phase 3."""

import pytest
import scipy.stats as stats

from app.core.config import settings
from app.techniques.fault_risk.data_loader import FaultRiskDataLoader
from app.techniques.fault_risk.occurrence_service import ProcessAOccurrenceService
from app.techniques.fault_risk.process_b_engine import (
    compute_allocation_out05,
    compute_beta_posterior_statistics,
    compute_diagnostics_out04,
    compute_secondary_hd_out06,
    evaluate_process_b,
)
import app.techniques.fault_risk.occurrence_service as service_module
import app.techniques.fault_risk.process_b_engine as engine_b_module
import app.techniques.fault_risk.process_a_engine as engine_a_module
import app.techniques.fault_risk.schemas as schemas_module


@pytest.fixture(scope="module")
def bundle():
    """Load and return dataset bundle for testing."""
    loader = FaultRiskDataLoader(settings.data_dir)
    return loader.load_data()


def test_process_b_data_integrity(bundle):
    """Verify Process B dataset integrity, event count, and single-event-per-die invariant."""
    dies = bundle.dies
    proc_b = bundle.process_b_events
    proc_a = bundle.process_a_events

    assert len(dies) == 76080
    assert len(proc_b) == 195
    assert len(proc_a) == 10272
    assert len(proc_a) + len(proc_b) == 10467

    # At most one Process B event per die
    counts_per_die = proc_b["die_id"].value_counts()
    assert counts_per_die.max() == 1
    assert proc_b["die_id"].nunique() == 195

    # All Process B events are on HD bitcells
    assert (proc_b["bitcell"] == "HD").all()

    # Process B fault types are exclusively DRDF and RDF
    assert set(proc_b["fault_type"].unique()) == {"DRDF", "RDF"}

    # Process B events are strictly tagged retention_bake
    assert (proc_b["event_source"] == "retention_bake").all()


def test_process_b_beta_posterior(bundle):
    """Verify Beta-Binomial working model posterior calculations against independent math."""
    diag = compute_diagnostics_out04(bundle)

    assert diag.total_simulated_dies == 76080
    assert diag.dynamic_event_dies == 195
    assert diag.max_events_per_die == 1
    assert diag.prior_alpha == 0.5
    assert diag.prior_beta == 0.5

    # Posterior parameters
    expected_alpha = 0.5 + 195  # 195.5
    expected_beta = 0.5 + 76080 - 195  # 75885.5
    assert diag.posterior_alpha == expected_alpha
    assert diag.posterior_beta == expected_beta

    stats_obj = diag.stats

    # Empirical proportion: 195 / 76080 ~ 0.00256309 (2,563.1 per million)
    expected_empirical = 195 / 76080
    assert abs(stats_obj.empirical_proportion - expected_empirical) < 1e-10
    assert stats_obj.events_per_million_dies == 2563.1

    # Posterior mean: alpha / (alpha + beta) = 195.5 / 76081 ~ 0.00256963
    expected_mean = expected_alpha / (expected_alpha + expected_beta)
    assert abs(stats_obj.posterior_mean - expected_mean) < 1e-10
    assert abs(stats_obj.posterior_mean_per_million - expected_mean * 1e6) < 1e-4

    # Independent scipy beta calculations
    expected_median = float(stats.beta.ppf(0.5, a=expected_alpha, b=expected_beta))
    expected_ci_lower = float(stats.beta.ppf(0.025, a=expected_alpha, b=expected_beta))
    expected_ci_upper = float(stats.beta.ppf(0.975, a=expected_alpha, b=expected_beta))
    expected_ucb = float(stats.beta.ppf(0.95, a=expected_alpha, b=expected_beta))

    assert abs(stats_obj.posterior_median - expected_median) < 1e-10
    assert abs(stats_obj.ci_lower_95 - expected_ci_lower) < 1e-10
    assert abs(stats_obj.ci_upper_95 - expected_ci_upper) < 1e-10
    assert abs(stats_obj.ucb_95 - expected_ucb) < 1e-10

    # Verify per million ranges
    # Contract 95% CI: [2222.0, 2942.0] events per million dies
    assert 2222.0 <= stats_obj.ci_lower_95_per_million <= 2223.0
    assert 2941.0 <= stats_obj.ci_upper_95_per_million <= 2942.0

    # Quantile ordering: lower < median < upper, and ucb (95%) < upper (97.5%)
    assert stats_obj.ci_lower_95 < stats_obj.posterior_median < stats_obj.ci_upper_95
    assert stats_obj.ucb_95 < stats_obj.ci_upper_95


def test_process_b_categorical_allocation(bundle):
    """Verify OUT-05 DRDF/RDF categorical allocation counts and percentages."""
    alloc = compute_allocation_out05(bundle)

    assert alloc.total_events == 195
    assert alloc.drdf_count == 132
    assert alloc.rdf_count == 63
    assert alloc.drdf_count + alloc.rdf_count == alloc.total_events

    # Percentages
    assert alloc.drdf_share_percent == 67.69
    assert alloc.rdf_share_percent == 32.31
    assert round(alloc.drdf_share_percent + alloc.rdf_share_percent, 1) == 100.0

    # Allocations list items
    alloc_map = {item.fault_type: item for item in alloc.allocations}
    assert alloc_map["DRDF"].count == 132
    assert alloc_map["DRDF"].share_percent == 67.69
    assert alloc_map["RDF"].count == 63
    assert alloc_map["RDF"].share_percent == 32.31


def test_process_b_secondary_hd_allocation_rate(bundle):
    """Verify OUT-06 secondary normalized HD descriptive allocation rate (~3.465 per million)."""
    # Using actual inventory exposure
    hd_out = compute_secondary_hd_out06(bundle, use_frozen_exposure=False)
    assert hd_out.dynamic_event_count == 195
    assert abs(hd_out.events_per_million_hd_ref_memories - 3.465) < 0.01
    assert hd_out.metric_label == "Secondary descriptive allocation rate only"
    assert "descriptive" in hd_out.description.lower()
    assert "independent per-memory" in hd_out.description.lower()

    # Using frozen contract exposure (56,280,720)
    hd_out_frozen = compute_secondary_hd_out06(bundle, use_frozen_exposure=True)
    assert hd_out_frozen.hd_reference_exposure == 56280720.0
    assert abs(hd_out_frozen.events_per_million_hd_ref_memories - 3.465) < 0.01


def test_process_b_mandatory_disclosures(bundle):
    """Verify all required Process B disclosures are present verbatim."""
    result = evaluate_process_b(bundle)

    assert result.pipeline_status == "success"
    disclosures = result.disclosures

    # Mandatory statements
    assert "process b represents a synthetic die-level dynamic-event process" in disclosures.model_scope.lower()
    assert "not an independent per-memory hazard" in disclosures.model_scope.lower()
    assert "all occurrence data in this prototype is synthetic" in disclosures.synthetic_data.lower()
    assert "binomial likelihood" in disclosures.working_model.lower()
    assert "beta posterior" in disclosures.working_model.lower()
    assert "does not capture the generator's full heterogeneity" in disclosures.working_model.lower()
    assert "not be interpreted as measured silicon dppm" in disclosures.no_silicon_claim.lower()
    assert "purely a secondary descriptive allocation rate" in disclosures.no_hazard_claim.lower()


def test_process_b_service_orchestration():
    """Verify ProcessAOccurrenceService runs Process B independently and preserves Process A."""
    service = ProcessAOccurrenceService()

    # Process B execution
    res_b = service.run_process_b()
    assert res_b.pipeline_status == "success"
    assert res_b.diagnostics_out04.total_simulated_dies == 76080
    assert res_b.diagnostics_out04.dynamic_event_dies == 195
    assert res_b.allocation_out05.drdf_count == 132
    assert res_b.allocation_out05.rdf_count == 63
    assert res_b.secondary_hd_out06.events_per_million_hd_ref_memories == 3.465

    # Process A execution (verifying complete isolation and non-interference)
    res_a = service.run_process_a()
    assert res_a.pipeline_status == "success"
    assert res_a.diagnostics_out01.total_dies == 76080
    assert res_a.diagnostics_out01.affected_dies_march == 8566
    assert len(res_a.estimates_out03.estimates) == 16


def test_process_b_output_boundaries_fail_closed():
    """Verify fail-closed architecture: no combined rates or prohibited methods exist."""
    prohibited_names = [
        "combine_process_a_and_b",
        "compute_toy_escape_risk",
        "multiply_occurrence_by_detection",
        "calculate_escape_dppm",
        "out08_combined_rates",
        "combine_posteriors",
        "combined_rates",
        "joint_escape_risk",
    ]

    for mod in [engine_b_module, engine_a_module, service_module, schemas_module]:
        for name in prohibited_names:
            assert not hasattr(mod, name), (
                f"Prohibited method/attribute {name} found in {mod.__name__}"
            )
