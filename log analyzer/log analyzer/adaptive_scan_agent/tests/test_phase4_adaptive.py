"""Phase 4 checks: current-die state, leakage, and a real reorder after a reveal."""

from dataclasses import fields

import numpy as np
import pytest

from ml.phase3_data import load_catalog
from ml.static_model import InitialStaticModel, logistic_pipeline
from ml.train import train_baseline
from recommendation.adaptive_engine import AdaptiveEngine
from recommendation.phase4_engine import (
    METHOD_NAIVE_BAYES,
    METHOD_STATIC,
    AdaptiveRecommendationEngine,
    remaining_rank_changes,
)
from recommendation.phase4_relationships import HistoryRelationship, SECOND_STAGE_FEATURES
from recommendation.phase4_state import AdaptiveDieState, PatternReveal
from simulation.adaptive_simulator import AdaptiveSimulationSession, HiddenPatternOracle
from simulation.simulator import ScanSimulator
from utils.errors import PhaseNotImplemented

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _perfect_history():
    """Patterns 1 and 3 fail together. Patterns 2 and 4 fail together."""
    labels = np.array(
        [
            [1, 0, 1, 0],
            [1, 0, 1, 0],
            [1, 0, 1, 0],
            [0, 1, 0, 1],
            [0, 1, 0, 1],
            [0, 1, 0, 1],
        ],
        dtype=np.int8,
    )
    compare_fail = labels.copy()
    masks = np.zeros_like(labels, dtype=np.uint32)
    return HistoryRelationship.from_history(labels, compare_fail, masks)


def _session(method: str, structured_label: list[int] | None = None) -> AdaptiveSimulationSession:
    relationship = _perfect_history()
    prior = np.full(4, 0.5)
    engine = AdaptiveRecommendationEngine(prior, relationship, method)
    oracle = HiddenPatternOracle(
        compare_fail=[1, 0, 1, 0],
        fail_records=[8, 0, 9, 0],
        total_records=[10, 10, 10, 10],
        vector_ids=[(2,), (), (2,), ()],
        hl_mismatch=[1, 0, 1, 0],
        lh_mismatch=[0, 0, 0, 0],
        structured_label=structured_label or [1, 0, 1, 0],
    )
    return AdaptiveSimulationSession("LOT_1", "DIE_01", oracle, engine)


def test_state_starts_empty_and_tracks_one_observation() -> None:
    state = AdaptiveDieState(lot_id="LOT_2", die_id="DIE_04", pattern_count=4)
    assert state.number_executed == 0
    assert state.unexecuted_patterns == [1, 2, 3, 4]
    assert state.observed_results == {}
    assert state.number_observed_failures == 0
    assert state.number_observed_passes == 0
    state.record(
        PatternReveal(
            pattern_id=2,
            observed_result="PASS",
            fail_records=0,
            total_records=10,
        )
    )
    assert state.executed_patterns == [2]
    assert state.unexecuted_patterns == [1, 3, 4]
    assert state.observed_results == {2: "PASS"}
    assert state.observed_pass_patterns == [2]
    assert state.observed_failure_patterns == []
    assert state.number_observed_passes == 1
    with pytest.raises(ValueError, match="already executed"):
        state.record(
            PatternReveal(pattern_id=2, observed_result="PASS", fail_records=0, total_records=10)
        )


def test_reveal_does_not_carry_the_structured_label() -> None:
    session = _session(METHOD_NAIVE_BAYES, structured_label=[1, 0, 1, 0])
    reveal = session.observe_result()
    names = {item.name for item in fields(reveal)}
    assert "structured_label" not in names
    assert "ground_truth" not in names
    assert reveal.observed_result == "FAIL"
    assert set(session.state.observed_results) == set()


def test_flipping_hidden_label_does_not_change_the_recommendation() -> None:
    first = _session(METHOD_NAIVE_BAYES, structured_label=[1, 0, 1, 0])
    second = _session(METHOD_NAIVE_BAYES, structured_label=[0, 1, 0, 1])
    assert first.next_pattern() == second.next_pattern()
    first.update_state(first.observe_result())
    second.update_state(second.observe_result())
    assert first.get_recommendation() == second.get_recommendation()


def test_fail_observation_reorders_unexecuted_patterns() -> None:
    session = _session(METHOD_NAIVE_BAYES)
    assert session.get_recommendation() == [1, 2, 3, 4]
    before = session.get_recommendation()
    reveal = session.observe_result()
    assert reveal.pattern_id == 1
    assert reveal.observed_result == "FAIL"
    session.update_state(reveal)
    after = session.get_recommendation()
    movement = remaining_rank_changes(before, after, executed_pattern=1)
    assert any(delta != 0 for _pattern, _old, _new, delta in movement)
    assert after[0] == 3
    assert after.index(3) < after.index(2)
    removed_only = [pattern_id for pattern_id in before if pattern_id != 1]
    assert after != removed_only


def test_static_ablation_does_not_reorder() -> None:
    adaptive = _session(METHOD_NAIVE_BAYES)
    frozen = _session(METHOD_STATIC)
    adaptive.update_state(adaptive.observe_result())
    before = frozen.get_recommendation()
    frozen.update_state(frozen.observe_result())
    after = frozen.get_recommendation()
    movement = remaining_rank_changes(before, after, executed_pattern=before[0])
    assert all(delta == 0 for _pattern, _old, _new, delta in movement)
    assert adaptive.get_recommendation() != frozen.get_recommendation()


def test_simulation_is_deterministic_and_hides_future_results() -> None:
    first = _session(METHOD_NAIVE_BAYES)
    second = _session(METHOD_NAIVE_BAYES)
    sequence = []
    for _ in range(4):
        recommendation = first.get_recommendation()
        assert set(recommendation) == set(first.state.unexecuted_patterns)
        reveal = first.observe_result()
        sequence.append((reveal.pattern_id, reveal.observed_result))
        first.update_state(reveal)
        assert set(first.state.observed_results) == set(first.state.executed_patterns)
        assert reveal.pattern_id not in first.state.unexecuted_patterns
    repeat = []
    for _ in range(4):
        reveal = second.observe_result()
        repeat.append((reveal.pattern_id, reveal.observed_result))
        second.update_state(reveal)
    assert sequence == repeat
    assert first.state.number_executed == 4
    assert first.state.unexecuted_patterns == []


def test_relationship_tables_ignore_a_die_outside_history() -> None:
    catalog = load_catalog(ROOT)
    history = list(range(1, catalog.n_dies))
    labels = catalog.label[history].copy()
    compare_fail = (catalog.fail_records[history] > 0).astype(np.uint8)
    masks = catalog.vector_mask[history].copy()
    before = HistoryRelationship.from_history(labels, compare_fail, masks)
    catalog.label[0, 3] = 1 - int(catalog.label[0, 3])
    catalog.fail_records[0, 3] = 0.0 if catalog.fail_records[0, 3] > 0 else 40.0
    after = HistoryRelationship.from_history(
        catalog.label[history],
        (catalog.fail_records[history] > 0).astype(np.uint8),
        catalog.vector_mask[history],
    )
    assert np.allclose(before.llr_fail, after.llr_fail)
    assert np.allclose(before.base_rate, after.base_rate)
    leaked = HistoryRelationship.from_history(
        catalog.label,
        (catalog.fail_records > 0).astype(np.uint8),
        catalog.vector_mask,
    )
    assert not np.allclose(before.base_rate, leaked.base_rate)


def test_second_stage_feature_names_are_current_die_evidence() -> None:
    assert "logit_pre_execution_score" in SECOND_STAGE_FEATURES
    assert "naive_bayes_llr" in SECOND_STAGE_FEATURES
    assert "structured_pattern_failure" not in SECOND_STAGE_FEATURES


def test_phase1_stubs_still_refuse_the_old_entry_points() -> None:
    with pytest.raises(PhaseNotImplemented):
        train_baseline()
    with pytest.raises(PhaseNotImplemented):
        AdaptiveEngine().update_and_rerank(None, None, None, [])
    with pytest.raises(PhaseNotImplemented):
        ScanSimulator().execute(1)
    pipeline = logistic_pipeline()
    model = InitialStaticModel(pipeline, ("pattern_id",))
    with pytest.raises(PhaseNotImplemented):
        model.predict_with_current_die_state(np.zeros((1, 1)), {"executed": []})
