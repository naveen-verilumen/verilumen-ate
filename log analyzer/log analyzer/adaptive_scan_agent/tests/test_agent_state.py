"""Phase 6 current-die state stores only revealed PASS/FAIL results."""

import pytest

from recommendation.state import AgentDieState


def _state() -> AgentDieState:
    return AgentDieState(die_id="DIE_01", lot_id="LOT_10", pattern_count=4)


def test_empty_state_has_every_pattern_remaining() -> None:
    state = _state()
    assert state.die_id == "DIE_01"
    assert state.lot_id == "LOT_10"
    assert state.candidate_patterns == [1, 2, 3, 4]
    assert state.executed_patterns == []
    assert state.remaining_patterns() == [1, 2, 3, 4]
    assert state.observed_results == {}
    assert state.observed_pass_patterns == []
    assert state.observed_failure_patterns == []
    assert state.number_executed == 0
    assert state.number_observed_passes == 0
    assert state.number_observed_failures == 0
    assert state.number_remaining == 4
    forbidden = " ".join(state.public_dict())
    assert "ground_truth" not in forbidden
    assert "structured" not in forbidden


def test_pass_and_fail_observations_are_stored() -> None:
    state = _state()
    state.record_observation(2, "PASS")
    state.record_observation(4, "FAIL")
    assert state.was_executed(2) is True
    assert state.was_executed(1) is False
    assert state.observed_result(2) == "PASS"
    assert state.observed_result(4) == "FAIL"
    assert state.observed_pass_patterns == [2]
    assert state.observed_failure_patterns == [4]
    assert state.number_observed_passes == 1
    assert state.number_observed_failures == 1
    assert state.remaining_patterns() == [1, 3]


def test_duplicate_observation_is_rejected() -> None:
    state = _state()
    state.record_observation(1, "FAIL")
    with pytest.raises(ValueError, match="already executed"):
        state.record_observation(1, "PASS")
    assert state.observed_results == {1: "FAIL"}


def test_unknown_pattern_is_rejected() -> None:
    state = _state()
    with pytest.raises(ValueError, match="not a candidate"):
        state.record_observation(0, "PASS")
    with pytest.raises(ValueError, match="not a candidate"):
        state.record_observation(5, "FAIL")
    assert state.number_executed == 0


def test_invalid_result_is_rejected() -> None:
    state = _state()
    with pytest.raises(ValueError, match="PASS or FAIL"):
        state.record_observation(1, "pass")
    with pytest.raises(ValueError, match="PASS or FAIL"):
        state.record_observation(1, "UNKNOWN")
    assert state.number_executed == 0
