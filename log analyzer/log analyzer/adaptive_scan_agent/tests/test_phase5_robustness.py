"""Phase 5 checks for leakage, ablations, and the canonical adaptive path."""

import json
from pathlib import Path

import numpy as np
import pytest

from ml.phase3_data import feature_columns, load_catalog
from ml.static_model import InitialStaticModel, logistic_pipeline
from ml.train import train_baseline
from recommendation.adaptive_engine import AdaptiveEngine
from recommendation.phase4_engine import (
    CANONICAL_ADAPTIVE_ENGINE,
    METHOD_NAIVE_BAYES,
    AdaptiveRecommendationEngine,
    rank_patterns,
)
from recommendation.phase4_relationships import HistoryRelationship, SECOND_STAGE_FEATURES
from recommendation.phase5_eval import permute_labels, silence_history
from simulation.simulator import ScanSimulator
from utils.errors import PhaseNotImplemented

ROOT = Path(__file__).resolve().parents[1]


def test_canonical_path_is_documented_and_stubs_still_raise() -> None:
    assert CANONICAL_ADAPTIVE_ENGINE.endswith("AdaptiveRecommendationEngine")
    assert "AdaptiveRecommendationEngine" in (AdaptiveEngine.__doc__ or "")
    with pytest.raises(PhaseNotImplemented):
        train_baseline()
    with pytest.raises(PhaseNotImplemented):
        AdaptiveEngine().update_and_rerank(None, None, None, [])
    with pytest.raises(PhaseNotImplemented):
        ScanSimulator().execute(1)
    model = InitialStaticModel(logistic_pipeline(), ("pattern_id",))
    with pytest.raises(PhaseNotImplemented):
        model.predict_with_current_die_state(np.zeros((1, 1)), {})
    assert "AdaptiveRecommendationEngine" in (model.predict_with_current_die_state.__doc__ or "")


def test_feature_lists_exclude_sidecars_and_filenames() -> None:
    names = " ".join(feature_columns(True) + SECOND_STAGE_FEATURES)
    for token in ("ground_truth", "generation_config", "manifest", "filename", "GOOD", "FAIL"):
        assert token not in names


def test_label_permutation_preserves_positive_counts() -> None:
    labels = np.array([[1, 0, 1, 0], [0, 0, 0, 1], [1, 1, 1, 0]], dtype=np.int8)
    permuted = permute_labels(labels, seed=7)
    assert permuted.shape == labels.shape
    assert permuted.sum() == labels.sum()
    assert list(permuted.sum(axis=1)) == list(labels.sum(axis=1))


def test_breaking_history_alignment_weakens_the_cofailure_update() -> None:
    labels = np.array([[1, 0, 1, 0]] * 6, dtype=np.int8)
    compare = labels.copy()
    masks = np.zeros_like(labels, dtype=np.uint32)
    original = HistoryRelationship.from_history(labels, compare, masks)
    # Same positive count on every pattern, opposite alignment with compare outcomes.
    broken = HistoryRelationship.from_history(np.fliplr(labels), compare, masks)
    obs_fail = np.array([1.0, 0.0, 0.0, 0.0])
    obs_pass = np.zeros(4)
    original_llr, _ = original.evidence(obs_fail, obs_pass)
    broken_llr, _ = broken.evidence(obs_fail, obs_pass)
    assert original_llr[2] > original_llr[1]
    assert broken_llr[2] < original_llr[2]


def test_silenced_history_preserves_a_strict_prior_order() -> None:
    labels = np.array([[1, 0, 1, 0], [0, 1, 0, 1]], dtype=np.float64)
    compare = np.array([[1, 0, 1, 0], [0, 1, 0, 1]], dtype=np.uint8)
    masks = np.zeros((2, 4), dtype=np.uint32)
    relationship = silence_history(HistoryRelationship.from_history(labels, compare, masks))
    prior = np.array([0.1, 0.4, 0.2, 0.3])
    engine = AdaptiveRecommendationEngine(prior, relationship, METHOD_NAIVE_BAYES)
    from recommendation.phase4_state import AdaptiveDieState, PatternReveal

    state = AdaptiveDieState("LOT_1", "DIE_01", pattern_count=4)
    state.record(PatternReveal(pattern_id=1, observed_result="FAIL", fail_records=3, total_records=10))
    assert engine.recommend(state) == rank_patterns(prior, [2, 3, 4])


def test_held_out_die_is_excluded_from_relationship_inputs() -> None:
    catalog = load_catalog(ROOT)
    from recommendation.phase4_eval import relationship_for

    history = list(range(1, catalog.n_dies))
    before = relationship_for(catalog, history)
    catalog.label[0, 4] = 1 - int(catalog.label[0, 4])
    after = relationship_for(catalog, history)
    assert np.allclose(before.llr_fail, after.llr_fail)
    assert 0 not in history


def test_saved_phase5_report_has_required_sections() -> None:
    path = ROOT / "reports" / "phase5_robustness_results.json"
    assert path.is_file()
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["canonical_engine"].endswith("AdaptiveRecommendationEngine")
    assert payload["evaluation_seeds"] == [42, 7, 21, 100, 123]
    assert payload["reproducibility"]["identical"] is True
    assert all(payload["leakage_checks"].values())
    assert "random_forest_naive_bayes" in payload["seed_summary"]
    for name in (
        "phase5_seed_results.csv",
        "phase5_ablation_results.csv",
        "phase5_negative_control.csv",
        "phase5_per_die_results.csv",
        "phase5_observation_order.csv",
        "phase5_robustness_report.md",
    ):
        assert (ROOT / "reports" / name).is_file()
    assert (ROOT / "docs" / "PHASE5_ROBUSTNESS_VALIDATION.md").is_file()
