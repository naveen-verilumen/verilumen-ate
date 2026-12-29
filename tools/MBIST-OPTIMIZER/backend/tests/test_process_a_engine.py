"""Unit tests for Process A Occurrence Estimation Engine in Technique 2 Stage 7B Phase 2."""

import pytest
import scipy.stats as stats

from app.core.config import settings
from app.techniques.fault_risk.data_loader import FaultRiskDataLoader
from app.techniques.fault_risk.occurrence_service import ProcessAOccurrenceService
from app.techniques.fault_risk.process_a_engine import (
    compute_allocation_out02,
    compute_diagnostics_out01,
    compute_estimates_out03,
    compute_exposures,
    compute_rate_statistics,
    evaluate_process_a,
)
import app.techniques.fault_risk.occurrence_service as service_module
import app.techniques.fault_risk.process_a_engine as engine_module
import app.techniques.fault_risk.schemas as schemas_module


@pytest.fixture(scope="module")
def bundle():
    """Load and return dataset bundle for testing."""
    loader = FaultRiskDataLoader(settings.data_dir)
    return loader.load_data()


def test_exposure_denominators(bundle):
    """Verify reference capacity and exposure calculation matches source inventory and reconciles within tolerance."""
    b_bar, e_hd, e_hc, e_total = compute_exposures(bundle)

    # Actual reference capacity
    assert abs(b_bar - 89753.4208) < 0.001

    # Actual inventory-derived exposures (not hardcoded)
    assert abs(e_hd - 56280650.40) < 1.0
    assert abs(e_hc - 30678789.60) < 1.0
    assert abs(e_total - 86959440.0) < 1.0
    assert abs((e_hd + e_hc) - e_total) < 1e-6

    # Reconciliation against frozen Phase 1.7 reference values within +-100 tolerance
    diag = compute_diagnostics_out01(bundle)
    assert diag.hd_exposure_reconciled is True
    assert diag.hc_exposure_reconciled is True
    assert abs(e_hd - diag.frozen_reference_exposure_hd) <= diag.exposure_tolerance
    assert abs(e_hc - diag.frozen_reference_exposure_hc) <= diag.exposure_tolerance


def test_out01_diagnostics(bundle):
    """Verify OUT-01 hierarchical diagnostics including dynamic affected dies (Amendment 1)."""
    diag = compute_diagnostics_out01(bundle)

    assert diag.total_dies == 76080
    # Amendment 1: verify dynamic affected dies from data
    assert diag.affected_dies_march == 8566
    assert diag.total_sram_memories == 1143
    assert diag.hd_sram_memories == 541
    assert diag.hc_sram_memories == 602
    assert diag.rom_memories_excluded == 57
    assert diag.process_a_events == 10272
    assert diag.process_b_events == 195

    # Check die-level moments
    assert abs(diag.die_level_mean_events - 0.1350) < 0.001
    assert abs(diag.die_level_variance - 0.1822) < 0.001
    assert abs(diag.die_level_dispersion_ratio - 1.349) < 0.01

    # Check wafer-level moments (240 wafers)
    assert abs(diag.wafer_level_mean_events - 42.80) < 0.01
    assert abs(diag.wafer_level_variance - 816.65) < 0.1
    assert abs(diag.wafer_level_dispersion_ratio - 19.08) < 0.1

    # Check lot-level moments (20 lots)
    assert abs(diag.lot_level_mean_events - 513.60) < 0.1
    assert abs(diag.lot_level_variance - 66668.88) < 1.0
    assert abs(diag.lot_level_dispersion_ratio - 129.81) < 0.1


def test_out02_conditional_allocation(bundle):
    """Verify OUT-02 conditional fault allocation across HD and HC subpopulations."""
    alloc = compute_allocation_out02(bundle)

    assert alloc.total_events == 10272
    assert alloc.hd_total_events == 6638
    assert alloc.hc_total_events == 3634
    assert alloc.hd_total_events + alloc.hc_total_events == alloc.total_events

    # Build dictionary by fault type
    alloc_map = {item.fault_type: item for item in alloc.allocations}

    expected_counts = {
        "SAF": (1973, 1678, 3651),
        "TF": (1166, 809, 1975),
        "CFid": (828, 401, 1229),
        "RDF": (855, 143, 998),
        "CFin": (567, 321, 888),
        "ADF": (405, 270, 675),
        "DRDF": (556, 3, 559),
        "WDF": (288, 9, 297),
    }

    for ft, (exp_hd, exp_hc, exp_tot) in expected_counts.items():
        item = alloc_map[ft]
        assert item.hd.count == exp_hd
        assert item.hc.count == exp_hc
        assert item.total.count == exp_tot
        assert item.hd.count + item.hc.count == item.total.count


def test_out03_gamma_poisson_estimates(bundle):
    """Verify OUT-03 marginal Poisson-Gamma working model estimates."""
    est = compute_estimates_out03(bundle)

    assert est.prior_alpha == 0.5
    assert est.prior_beta == 50000.0
    # Strictly 8 fault families x 2 subpopulations (HD, HC) = 16 estimates total (Overall removed)
    assert len(est.estimates) == 8 * 2

    subpopulations = {item.subpopulation for item in est.estimates}
    assert subpopulations == {"HD", "HC"}
    assert "Overall" not in subpopulations

    for item in est.estimates:
        # Check posterior parameters
        assert item.alpha_post == 0.5 + item.event_count
        assert item.beta_post == 50000.0 + item.exposure

        stats_obj = item.stats
        # Check mean
        expected_mean = item.alpha_post / item.beta_post
        assert abs(stats_obj.rate_mean - expected_mean) < 1e-12

        # Check CI ordering
        assert stats_obj.rate_ci_lower_95 < stats_obj.rate_median < stats_obj.rate_ci_upper_95

        # Check DPPM scaling
        assert abs(stats_obj.dppm_mean - stats_obj.rate_mean * 1e6) < 1e-6
        assert abs(stats_obj.dppm_median - stats_obj.rate_median * 1e6) < 1e-6
        assert abs(stats_obj.dppm_ci_lower_95 - stats_obj.rate_ci_lower_95 * 1e6) < 1e-6
        assert abs(stats_obj.dppm_ci_upper_95 - stats_obj.rate_ci_upper_95 * 1e6) < 1e-6
        assert abs(stats_obj.dppm_ucb_95 - stats_obj.rate_ucb_95 * 1e6) < 1e-6

        # Check that two-sided 95% upper bound and one-sided 95% UCB are distinct
        assert stats_obj.rate_ci_upper_95 != stats_obj.rate_ucb_95


def test_zero_event_credible_bounds():
    """Verify zero-event Gamma credible bounds per Amendment 2.

    Distinguishes one-sided 95% UCB (1.9207 / beta_post) from
    two-sided 95% upper endpoint (2.5011 / beta_post).
    """
    exposure = 86959440.0
    prior_beta = 50000.0
    beta_post = prior_beta + exposure

    alpha_post, b_post, stat = compute_rate_statistics(count=0, exposure=exposure)

    assert alpha_post == 0.5
    assert b_post == beta_post

    expected_ucb = 1.920729 / beta_post
    expected_ci_upper = 2.501146 / beta_post

    # Verify one-sided 95% UCB matches 1.9207 / beta_post to within 0.1%
    assert abs(stat.rate_ucb_95 - expected_ucb) / expected_ucb < 0.001

    # Verify two-sided 95% upper bound matches 2.5011 / beta_post to within 0.5%
    assert abs(stat.rate_ci_upper_95 - expected_ci_upper) / expected_ci_upper < 0.005

    # Crucial Amendment 2 assertion: UCB and CI Upper must NOT be conflated
    assert stat.rate_ucb_95 < stat.rate_ci_upper_95


def test_mandatory_disclosures(bundle):
    """Verify presence of all 5 mandatory UI disclosures in evaluate_process_a output."""
    result = evaluate_process_a(bundle)

    assert result.pipeline_status == "success"
    disclosures = result.disclosures

    assert "synthetic" in disclosures.synthetic_data.lower()
    assert "process a" in disclosures.model_scope.lower()
    assert "marginal poisson-gamma" in disclosures.working_model.lower()
    assert "reference-capacity equivalent" in disclosures.exposure_basis.lower()
    assert "escape" in disclosures.no_escape_claim.lower()


def test_occurrence_service():
    """Verify ProcessAOccurrenceService orchestration and caching."""
    service = ProcessAOccurrenceService()
    result = service.run_process_a()

    assert result.pipeline_status == "success"
    assert result.diagnostics_out01.total_dies == 76080
    assert result.diagnostics_out01.affected_dies_march == 8566
    assert len(result.allocation_out02.allocations) == 8
    assert len(result.estimates_out03.estimates) == 16

    # Verify cached bundle access
    bundle1 = service.get_bundle()
    bundle2 = service.get_bundle()
    assert bundle1 is bundle2


def test_prohibited_interfaces_absent():
    """Verify fail-closed boundary: prohibited functions must NOT exist (Amendment 3)."""
    prohibited_names = [
        "combine_process_a_and_b",
        "compute_toy_escape_risk",
        "multiply_occurrence_by_detection",
        "calculate_escape_dppm",
        "combine_posteriors",
        "out08_combined_rates",
    ]

    for mod in [engine_module, service_module, schemas_module]:
        for name in prohibited_names:
            assert not hasattr(mod, name), f"Prohibited function or symbol {name} found in {mod.__name__}"
