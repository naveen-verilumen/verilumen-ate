"""Phase 10 workflow validation.

Catalog sessions use the frozen Random Forest ranking. The synthetic PASS and
FAIL checks stay on AdaptivePatternAgent and may reorder after an observation.
"""

import numpy as np
import pytest

from evaluation.phase10_end_to_end import _ranked_ids, _start_agent, _synthetic_agent, run_phase10
from recommendation.recommender import AdaptivePatternAgent
from recommendation.rf_live import RandomForestLiveAgent, RandomForestLiveHistory


@pytest.fixture(scope="module")
def report() -> dict:
    return run_phase10()


def test_frequency_initial_order_prefers_the_higher_rate(report: dict) -> None:
    check = report["checks"]["frequency_no_observations"]
    assert check["passed"] is True
    assert check["policy"] == "frequency_adaptive"
    assert check["observations"] == 0
    assert check["agent_first_pattern_id"] == check["frequency_order_first_pattern_id"]
    assert check["history_die_count"] == 53
    assert check["first_rate"] == pytest.approx(check["first_count"] / 53)
    assert check["catalog_higher_count"] == 15
    assert check["catalog_lower_count"] == 11
    assert check["catalog_higher_rank"] < check["catalog_lower_rank"]
    assert check["example_15_count"] == 15
    assert check["example_10_count"] == 10
    assert check["example_15_rank"] < check["example_10_rank"]
    assert check["example_history_dies"] == 53


def test_ml_initial_prior_is_not_the_historical_rate(report: dict) -> None:
    check = report["checks"]["ml_no_observations"]
    assert check["passed"] is True
    assert check["policy"] == "ml_adaptive"
    assert check["observations"] == 0
    assert check["omitted_policy"] == "ml_adaptive"
    assert check["model_prior"] != pytest.approx(check["historical_rate"], abs=1e-4)
    assert check["frequency_monotonicity_imposed"] is False
    assert check["inversion_higher_rate_pattern_id"] != check["inversion_lower_rate_pattern_id"]


def test_pass_changes_rank_beyond_removal(report: dict) -> None:
    """Offline synthetic agent. A live session must not reorder on PASS."""
    check = report["checks"]["pass_adaptation"]
    assert check["passed"] is True
    assert check["observation"] == "PASS"
    assert check["observed_pattern_id"] not in check["remaining_order"]
    assert check["remaining_order"] != check["static_removal_order"]
    assert check["ranking_changed_beyond_removal"] is True
    assert check["hidden_flip_changed_recommendation"] is False


def test_fail_removes_the_pattern_and_keeps_the_policy(report: dict) -> None:
    check = report["checks"]["fail_adaptation"]
    assert check["passed"] is True
    assert check["observation"] == "FAIL"
    assert check["adaptive_evidence_incorporated"] is True
    assert check["api_policy_after_fail"] == "frequency_adaptive"
    assert check["future_results_in_state"] is False


def test_repeated_recommendations_are_unique(report: dict) -> None:
    check = report["checks"]["multiple_observations"]
    assert check["passed"] is True
    assert len(check["recommendations"]) == 3
    assert len(set(check["recommendations"])) == 3
    assert check["duplicate_recommendations"] == 0
    assert set(check["observations"]) <= {"PASS", "FAIL"}


def test_reset_restores_both_policies(report: dict) -> None:
    check = report["checks"]["reset"]
    assert check["passed"] is True
    for policy in ("frequency_adaptive", "ml_adaptive"):
        row = check[policy]
        assert row["policy"] == policy
        assert row["executed_patterns"] == []
        assert row["observations"] == 0
        assert row["restored_pattern_id"] == row["initial_pattern_id"]


def test_policy_sessions_do_not_share_observations(report: dict) -> None:
    check = report["checks"]["policy_isolation"]
    assert check["passed"] is True
    assert check["frequency_executed_after_ml_observation"] == 0
    assert check["ml_executed_after_frequency_observation"] == 1


def test_dies_do_not_share_observations(report: dict) -> None:
    check = report["checks"]["session_isolation"]
    assert check["passed"] is True
    assert check["policy"] == "frequency_adaptive"
    assert check["second_lot"] == "LOT_2"
    assert check["second_die"] == "DIE_01"
    assert check["second_executed_before_its_own_observation"] == 0
    assert check["first_executed_after_second_observation"] == 1


def test_hidden_labels_do_not_change_the_live_recommendation(report: dict) -> None:
    check = report["checks"]["leakage"]
    assert check["passed"] is True
    assert check["recommendation_before_flip"] == check["recommendation_after_flip"]
    assert check["hidden_field_status"] == 400
    assert check["forbidden_keys_in_response"] == []
    assert check["evaluator_owns_structured_labels"] is True


def test_api_reports_the_selected_policy(report: dict) -> None:
    check = report["checks"]["api"]
    assert check["passed"] is True
    assert check["default_policy"] == "ml_adaptive"
    assert check["invalid_policy_status"] == 400
    assert check["invalid_policy_detail"] == "Policy must be ml_adaptive or frequency_adaptive."
    assert "frequency_adaptive" in check["policies_reported"]
    assert check["policies_reported"][0] == "ml_adaptive"


def test_dashboard_contract_keeps_the_prior_labels(report: dict) -> None:
    check = report["checks"]["dashboard_contract"]
    assert check["passed"] is True
    assert check["ml_prior_label"] == "Model Prior"
    assert check["frequency_prior_label"] == "Historical Frequency Prior"
    assert "Adaptive Score" in check["shared_labels"]
    assert "Historical Structured-Failure Count" in check["shared_labels"]
    assert "Historical Structured-Failure Rate" in check["shared_labels"]
    assert "dies" in check["ml_rate_display"]
    assert "dies" not in check["ml_model_prior_display"]
    assert "dies" in check["frequency_rate_display"]


def test_agent_state_records_only_executed_patterns(report: dict) -> None:
    check = report["checks"]["agent_state"]
    metrics = report["metrics"]["synthetic_complete"]
    assert check["passed"] is True
    assert check["remaining_patterns"] == 0
    assert len(check["executed_patterns"]) == 4
    assert len(set(check["executed_patterns"])) == 4
    assert check["duplicate_recommendations"] == 0
    assert metrics["label"] == "Phase 10 workflow validation"
    assert metrics["duplicate_recommendations"] == 0
    assert metrics["structured_failures_discovered"] == 2
    assert metrics["remaining_patterns"] == 0


def test_replay_matches_and_prefix_metrics_exist(report: dict) -> None:
    check = report["checks"]["determinism"]
    assert check["passed"] is True
    assert check["sequences_identical"] is True
    assert check["synthetic_steps"] == 4
    assert check["frequency_steps"] == 20
    assert check["ml_steps"] == 20
    for name in ("catalog_frequency_prefix", "catalog_ml_prefix"):
        metrics = report["metrics"][name]
        assert metrics["label"] == "Phase 10 workflow validation"
        assert metrics["total_recommendations"] == 20
        assert metrics["unique_recommendations"] == 20
        assert metrics["duplicate_recommendations"] == 0
        assert metrics["remaining_patterns"] == 180
        assert "cumulative_structured_failures_at_5" in metrics
        assert "cumulative_structured_failures_at_10" in metrics
        assert "cumulative_structured_failures_at_20" in metrics
    assert report["passed"] is True
    assert report["replaces_phase7_benchmark"] is False
    assert report["hardware_execution"] is False


def test_each_history_type_stays_on_its_own_agent() -> None:
    offline, history, _hidden = _synthetic_agent()
    live_history = RandomForestLiveHistory(
        prior=np.array(history.prior, copy=True),
        structured_failure_count=np.array(history.structured_failure_count, copy=True),
        structured_failure_rate=np.array(history.structured_failure_rate, copy=True),
        history_size=int(history.history_size),
        lot_breakdown=tuple(tuple() for _ in range(history.prior.shape[0])),
        history_indices=(0,),
    )
    with pytest.raises(TypeError, match="AdaptiveHistory"):
        AdaptivePatternAgent(live_history)
    with pytest.raises(TypeError, match="RandomForestLiveHistory"):
        RandomForestLiveAgent(history)

    live = _start_agent(live_history, "DIE_LIVE", "LOT_1")
    assert isinstance(live, RandomForestLiveAgent)
    assert isinstance(offline, AdaptivePatternAgent)
    assert live.recommend_next().source == "random_forest"
    assert offline.recommend_next().source == "static_prior"

    first = live.recommend_next().pattern_id
    assert offline.recommend_next().pattern_id == first
    removal = [pattern_id for pattern_id in _ranked_ids(live) if pattern_id != first]
    live.observe(first, "PASS")
    offline.observe(first, "PASS")
    assert _ranked_ids(live) == removal
    assert first not in _ranked_ids(live)
    assert first not in _ranked_ids(offline)
    assert _ranked_ids(offline) != removal
