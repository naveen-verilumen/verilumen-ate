"""Phase 2 contracts: target separation, splits, and leakage exclusions."""

import json
from pathlib import Path

from specification.phase2_analysis import analyze
from specification.phase2_contract import (
    ADAPTIVE_FEATURE_COLUMNS,
    FORBIDDEN_FEATURE_COLUMNS,
    INITIAL_FEATURE_COLUMNS,
    SAME_LOT_FEATURE_COLUMNS,
    historical_structured_rate,
    leave_one_die_out,
    leave_one_lot_out,
    structured_target_from_record,
)

ROOT = Path(__file__).resolve().parents[1]


def test_structured_label_matches_fail_count_gap_and_is_not_any_fail() -> None:
    target, leakage = analyze(ROOT)
    assert target["rows"] == 10800
    assert target["positives"] == 945
    assert target["negatives"] == 9855
    assert target["positives_per_fail_die"] == [35]
    assert target["positives_per_good_die"] == [0]
    assert target["filename_quality_mismatches"] == []
    assert target["separation"]["gap_holds"] is True
    assert target["separation"]["rows_where_sidecar_label_differs_from_fail_records_gap"] == 0
    assert target["fail_record_ranges"]["good_background"]["max"] == 12
    assert target["fail_record_ranges"]["fail_unlisted"]["max"] == 0
    assert target["fail_record_ranges"]["fail_structured"]["min"] == 13
    assert target["any_fail_rollup_is_the_target"] is False
    assert target["filename_class_is_the_target"] is False
    assert target["ground_truth_used_for_label"] is True
    assert target["ground_truth_used_as_feature"] is False
    assert leakage["leave_one_die_out"]["target_in_history"] == 0
    assert leakage["leave_one_lot_out"]["held_out_lot_in_history"] == 0
    assert leakage["leave_one_die_out"]["folds"] == 54
    assert leakage["leave_one_lot_out"]["folds"] == 9


def test_saved_reports_match_the_analysis() -> None:
    target, leakage = analyze(ROOT)
    saved_target = json.loads((ROOT / "reports" / "phase2_target_analysis.json").read_text(encoding="utf-8"))
    saved_leakage = json.loads((ROOT / "reports" / "phase2_leakage_analysis.json").read_text(encoding="utf-8"))
    assert saved_target == target
    assert saved_leakage == leakage


def test_good_record_without_a_list_is_negative_and_fail_list_is_membership() -> None:
    assert structured_target_from_record({"quality": "GOOD"}, 1) == 0
    assert structured_target_from_record(
        {"quality": "FAIL", "failed_patterns": [4, 9]}, 4
    ) == 1
    assert structured_target_from_record(
        {"quality": "FAIL", "failed_patterns": [4, 9]}, 5
    ) == 0


def test_history_rejects_the_target_die_and_ignores_other_patterns() -> None:
    history = [
        ("LOT_1", "DIE_01_GOOD", 4, 0),
        ("LOT_2", "DIE_04_FAIL", 4, 1),
        ("LOT_2", "DIE_04_FAIL", 9, 1),
        ("LOT_3", "DIE_05_FAIL", 4, 0),
    ]
    rate = historical_structured_rate(history, 4, "LOT_9", "DIE_04_FAIL")
    assert rate == 1 / 3
    try:
        historical_structured_rate(history, 4, "LOT_2", "DIE_04_FAIL")
    except ValueError as exc:
        assert "leaked" in str(exc)
    else:
        raise AssertionError("target die was accepted as history")


def test_folds_keep_the_holdout_out_of_history() -> None:
    dies = [
        ("LOT_1", "DIE_01_GOOD"),
        ("LOT_1", "DIE_04_FAIL"),
        ("LOT_2", "DIE_01_GOOD"),
        ("LOT_2", "DIE_04_FAIL"),
    ]
    for fold in leave_one_die_out(dies):
        assert (fold["target_lot"], fold["target_die"]) not in fold["history"]
        assert all(lot == fold["target_lot"] for lot, _die in fold["same_lot_history"])
    for fold in leave_one_lot_out(dies):
        assert fold["same_lot_history"] == []
        assert all(lot != fold["target_lot"] for lot, _die in fold["history"])
        assert set(fold["target_dies"]) == {
            die for lot, die in dies if lot == fold["target_lot"]
        }


def test_initial_features_do_not_include_outcomes_or_adaptive_state() -> None:
    forbidden = set(FORBIDDEN_FEATURE_COLUMNS)
    initial = set(INITIAL_FEATURE_COLUMNS)
    adaptive = set(ADAPTIVE_FEATURE_COLUMNS)
    same_lot = set(SAME_LOT_FEATURE_COLUMNS)
    assert initial.isdisjoint(forbidden)
    assert initial.isdisjoint(adaptive)
    assert same_lot.isdisjoint(forbidden)
    assert "structured_pattern_failure" in forbidden
    assert "filename_quality_class" in forbidden
    assert "pattern_id" in initial
