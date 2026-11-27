"""Target, split, and feature rules for Phase 2.

This module records decisions. It does not train a model, rank patterns,
or read a target die's own outcome into that die's historical features.
"""

from __future__ import annotations

FORBIDDEN_FEATURE_COLUMNS = (
    "structured_pattern_failure",
    "pattern_failed",
    "fail_records",
    "pass_records",
    "failure_rate",
    "failing_vector_count",
    "failing_vector_ids",
    "first_failure_cycle",
    "last_failure_cycle",
    "HL_mismatch_count",
    "LH_mismatch_count",
    "filename_quality_class",
    "ground_truth_failed_patterns",
    "ground_truth_failure_profile",
    "generator_fail_channels",
    "generator_fail_mode",
)

INITIAL_FEATURE_COLUMNS = (
    "pattern_id",
    "historical_structured_failure_count",
    "historical_structured_failure_rate",
    "historical_structured_lot_count",
    "historical_mean_fail_records_on_structured_hits",
    "historical_vector_ids_seen_on_structured_hits",
)

# Same-lot history is legal only when other dies from that lot are already
# in the history partition. Leave-one-lot-out has no such dies.
SAME_LOT_FEATURE_COLUMNS = (
    "same_lot_historical_structured_failure_count",
    "same_lot_historical_structured_failure_rate",
)

ADAPTIVE_FEATURE_COLUMNS = (
    "patterns_already_executed",
    "structured_or_compare_failures_observed",
    "current_die_observed_compare_failure_rate",
    "observed_failing_vector_ids",
    "observed_mismatch_counts",
    "overlap_with_historical_structured_patterns",
)

PRIMARY_SPLIT = "leave_one_die_out"
SECONDARY_SPLIT = "leave_one_lot_out"


def structured_target_from_record(body: dict | None, pattern_id: int) -> int:
    """Label one pattern from a ground_truth die record.

    GOOD records have no ``failed_patterns`` list. That empty structured set
    is a negative label, not a missing label. FAIL records list the structured
    patterns. The filename class is not consulted.
    """
    if not body:
        raise KeyError("die is missing from ground_truth.json")
    listed = body.get("failed_patterns")
    if listed is None:
        if body.get("quality") != "GOOD":
            raise ValueError("only GOOD records may omit failed_patterns")
        return 0
    return 1 if int(pattern_id) in {int(value) for value in listed} else 0


def historical_structured_rate(
    history: list[tuple[str, str, int, int]],
    pattern_id: int,
    target_lot: str,
    target_die: str,
) -> float:
    """Fraction of history dies on which this pattern is a structured failure.

    ``history`` rows are ``(lot_id, die_id, pattern_id, structured_label)``.
    The target die must not appear. Returns 0.0 when history has no dies.
    """
    seen = set()
    hits = set()
    for lot_id, die_id, row_pattern, label in history:
        if lot_id == target_lot and die_id == target_die:
            raise ValueError("target die leaked into historical features")
        seen.add((lot_id, die_id))
        if row_pattern == pattern_id and int(label) == 1:
            hits.add((lot_id, die_id))
    if not seen:
        return 0.0
    return len(hits) / len(seen)


def leave_one_die_out(dies: list[tuple[str, str]]) -> list[dict]:
    """One fold per die. History is every other die."""
    folds = []
    for lot_id, die_id in dies:
        target = (lot_id, die_id)
        folds.append(
            {
                "split": PRIMARY_SPLIT,
                "target_lot": lot_id,
                "target_die": die_id,
                "history": [pair for pair in dies if pair != target],
                "same_lot_history": [
                    pair for pair in dies if pair[0] == lot_id and pair != target
                ],
            }
        )
    return folds


def leave_one_lot_out(dies: list[tuple[str, str]]) -> list[dict]:
    """One fold per lot. No die from the held-out lot is history."""
    lots = []
    for lot_id, _die_id in dies:
        if lot_id not in lots:
            lots.append(lot_id)
    folds = []
    for lot_id in lots:
        held = [pair for pair in dies if pair[0] == lot_id]
        folds.append(
            {
                "split": SECONDARY_SPLIT,
                "target_lot": lot_id,
                "target_dies": [die_id for _lot, die_id in held],
                "history": [pair for pair in dies if pair[0] != lot_id],
                "same_lot_history": [],
            }
        )
    return folds
