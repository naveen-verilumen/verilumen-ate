"""Measure the structured-failure label against compare counts.

Reads the processed pattern table and ground_truth.json. Does not modify
logs and does not train.
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

from specification.phase2_contract import (
    ADAPTIVE_FEATURE_COLUMNS,
    FORBIDDEN_FEATURE_COLUMNS,
    INITIAL_FEATURE_COLUMNS,
    PRIMARY_SPLIT,
    SAME_LOT_FEATURE_COLUMNS,
    SECONDARY_SPLIT,
    leave_one_die_out,
    leave_one_lot_out,
    structured_target_from_record,
)


def _jaccard(left: set[int], right: set[int]) -> float:
    union = left | right
    if not union:
        return 0.0
    return len(left & right) / len(union)


def _pattern_set_overlap(truth: dict) -> dict:
    """How much FAIL-die structured pattern sets repeat within and across lots."""
    records = []
    for lot_id, dies in truth.items():
        for die_id, body in dies.items():
            if body.get("quality") != "FAIL":
                continue
            records.append((lot_id, frozenset(int(value) for value in body["failed_patterns"])))
    within = []
    across = []
    for index, (lot_a, set_a) in enumerate(records):
        for lot_b, set_b in records[index + 1 :]:
            score = _jaccard(set(set_a), set(set_b))
            if lot_a == lot_b:
                within.append(score)
            else:
                across.append(score)
    def pack(values: list[float]) -> dict:
        ordered = sorted(values)
        return {
            "pairs": len(ordered),
            "min": ordered[0],
            "mean": sum(ordered) / len(ordered),
            "max": ordered[-1],
        }
    return {"within_lot": pack(within), "across_lots": pack(across)}


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _die_number(die_id: str) -> str:
    parts = die_id.split("_")
    if len(parts) < 2 or not parts[1].isdigit():
        raise ValueError(f"unrecognized die id {die_id}")
    return f"DIE_{parts[1]}"


def _filename_class(die_id: str) -> str:
    if die_id.endswith("_GOOD"):
        return "GOOD"
    if die_id.endswith("_FAIL"):
        return "FAIL"
    raise ValueError(f"die id has no GOOD/FAIL suffix: {die_id}")


def load_ground_truth(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def analyze(root: Path | None = None) -> tuple[dict, dict]:
    base = root or project_root()
    from ml.dataset_paths import resolve_ground_truth

    truth_path = resolve_ground_truth(base)
    table_path = base / "data" / "processed" / "pattern_level.csv"
    truth = load_ground_truth(truth_path)
    with table_path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    buckets: dict[str, list[int]] = {
        "good_background": [],
        "fail_structured": [],
        "fail_unlisted": [],
    }
    vector_buckets: dict[str, list[int]] = {name: [] for name in buckets}
    positives = 0
    per_die: Counter[tuple[str, str]] = Counter()
    quality_mismatches = []
    dies: list[tuple[str, str]] = []
    seen_dies: set[tuple[str, str]] = set()

    for row in rows:
        lot_id = row["lot_id"]
        die_id = row["die_id"]
        pattern_id = int(row["pattern_id"])
        fail_records = int(row["fail_records"])
        failing_vectors = int(row["failing_vector_count"])
        gt_die = _die_number(die_id)
        body = truth[lot_id][gt_die]
        filename_class = _filename_class(die_id)
        if body.get("quality") != filename_class:
            quality_mismatches.append(
                {"lot_id": lot_id, "die_id": die_id, "sidecar_quality": body.get("quality")}
            )
        label = structured_target_from_record(body, pattern_id)
        positives += label
        key = (lot_id, die_id)
        if key not in seen_dies:
            seen_dies.add(key)
            dies.append(key)
        per_die[key] += label
        if filename_class == "GOOD":
            bucket = "good_background"
        elif label == 1:
            bucket = "fail_structured"
        else:
            bucket = "fail_unlisted"
        buckets[bucket].append(fail_records)
        vector_buckets[bucket].append(failing_vectors)

    def summary(values: list[int]) -> dict:
        ordered = sorted(values)
        return {
            "rows": len(ordered),
            "min": ordered[0],
            "max": ordered[-1],
            "median_upper": ordered[len(ordered) // 2],
            "zeros": sum(value == 0 for value in ordered),
        }

    good_max = max(buckets["good_background"])
    structured_min = min(buckets["fail_structured"])
    unlisted_max = max(buckets["fail_unlisted"])
    gap_holds = structured_min > good_max and structured_min > unlisted_max
    equivalent_rule = "fail_records >= structured_min"
    disagree = 0
    for row in rows:
        body = truth[row["lot_id"]][_die_number(row["die_id"])]
        label = structured_target_from_record(body, int(row["pattern_id"]))
        by_gap = int(int(row["fail_records"]) >= structured_min)
        disagree += int(label != by_gap)

    good_dies = [key for key in dies if key[1].endswith("_GOOD")]
    fail_dies = [key for key in dies if key[1].endswith("_FAIL")]
    positive_counts = sorted({per_die[key] for key in fail_dies})
    good_positive_counts = sorted({per_die[key] for key in good_dies})

    target = {
        "prediction_unit": "die x pattern",
        "target_name": "structured_pattern_failure",
        "positive_class": (
            "pattern_id is listed in ground_truth.json failed_patterns for that die"
        ),
        "negative_class": (
            "pattern_id is not in that list. GOOD dies have no list, so every "
            "pattern on a GOOD die is negative."
        ),
        "rows": len(rows),
        "positives": positives,
        "negatives": len(rows) - positives,
        "positive_rate": positives / len(rows),
        "good_dies": len(good_dies),
        "fail_dies": len(fail_dies),
        "positives_per_fail_die": positive_counts,
        "positives_per_good_die": good_positive_counts,
        "filename_quality_mismatches": quality_mismatches,
        "fail_record_ranges": {name: summary(values) for name, values in buckets.items()},
        "failing_vector_ranges": {
            name: summary(values) for name, values in vector_buckets.items()
        },
        "separation": {
            "good_background_fail_records_max": good_max,
            "fail_unlisted_fail_records_max": unlisted_max,
            "structured_fail_records_min": structured_min,
            "gap_holds": gap_holds,
            "rows_where_sidecar_label_differs_from_fail_records_gap": disagree,
            "equivalent_log_rule_on_this_dataset": equivalent_rule if gap_holds else None,
        },
        "any_fail_rollup_is_the_target": False,
        "filename_class_is_the_target": False,
        "ground_truth_used_for_label": True,
        "ground_truth_used_as_feature": False,
        "good_dies_in_training": "included_as_negatives",
        "fail_dies_in_training": "included",
        "primary_split": PRIMARY_SPLIT,
        "secondary_split": SECONDARY_SPLIT,
    }

    overlap = _pattern_set_overlap(truth)
    die_folds = leave_one_die_out(dies)
    lot_folds = leave_one_lot_out(dies)
    leakage = {
        "primary_split": PRIMARY_SPLIT,
        "secondary_split": SECONDARY_SPLIT,
        "leave_one_die_out": {
            "folds": len(die_folds),
            "history_dies_per_fold": sorted({len(fold["history"]) for fold in die_folds}),
            "same_lot_history_dies_per_fold": sorted(
                {len(fold["same_lot_history"]) for fold in die_folds}
            ),
            "target_in_history": sum(
                (fold["target_lot"], fold["target_die"]) in fold["history"] for fold in die_folds
            ),
        },
        "leave_one_lot_out": {
            "folds": len(lot_folds),
            "history_dies_per_fold": sorted({len(fold["history"]) for fold in lot_folds}),
            "same_lot_history_dies_per_fold": sorted(
                {len(fold["same_lot_history"]) for fold in lot_folds}
            ),
            "held_out_lot_in_history": sum(
                any(lot == fold["target_lot"] for lot, _die in fold["history"])
                for fold in lot_folds
            ),
        },
        "forbidden_feature_columns": list(FORBIDDEN_FEATURE_COLUMNS),
        "initial_feature_columns": list(INITIAL_FEATURE_COLUMNS),
        "same_lot_feature_columns": list(SAME_LOT_FEATURE_COLUMNS),
        "adaptive_feature_columns": list(ADAPTIVE_FEATURE_COLUMNS),
        "same_lot_features_in_primary_split": True,
        "same_lot_features_in_secondary_split": False,
        "chronology": (
            "START_TIME is not a proven test order. History is the complement "
            "of the holdout, not an earlier timestamp."
        ),
        "structured_pattern_set_overlap": overlap,
    }
    return target, leakage
