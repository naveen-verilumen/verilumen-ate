"""Lot and dataset pattern-failure frequencies.

These tables describe the fully observed sample. They are not model features.
Phase 2 must rebuild historical features from other dies only, so a pattern's
own result cannot leak into its prediction.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from analysis.pattern_analyzer import PatternRow


@dataclass(frozen=True)
class LotSummary:
    lot_id: str
    total_dies: int
    good_dies: int
    fail_dies: int
    pattern_failure_counts: dict[int, int]
    repeated_pattern_ids: tuple[int, ...]
    patterns_unique_within_lot: dict[str, tuple[int, ...]]
    fail_class_repeated_pattern_ids: tuple[int, ...]
    fail_class_patterns_unique_within_lot: dict[str, tuple[int, ...]]


@dataclass(frozen=True)
class DatasetPatternStats:
    patterns_failing_in_multiple_lots: tuple[int, ...]
    lot_count_by_pattern: dict[int, int]
    patterns_unique_to_one_die: tuple[tuple[int, str, str], ...]
    fail_class_patterns_failing_in_multiple_lots: tuple[int, ...]
    fail_class_patterns_unique_to_one_die: tuple[tuple[int, str, str], ...]


def _die_keys(rows: list[PatternRow]) -> list[tuple[str, str, str]]:
    seen: dict[tuple[str, str], str] = {}
    for row in rows:
        seen[(row.lot_id, row.die_id)] = row.die_type
    return [(lot, die, seen[(lot, die)]) for lot, die in sorted(seen)]


def summarize_lot(lot_id: str, rows: list[PatternRow]) -> LotSummary:
    lot_rows = [row for row in rows if row.lot_id == lot_id]
    dies = _die_keys(lot_rows)
    counts: dict[int, int] = defaultdict(int)
    owners: dict[int, list[str]] = defaultdict(list)
    fail_counts: dict[int, int] = defaultdict(int)
    fail_owners: dict[int, list[str]] = defaultdict(list)
    for _lot, die_id, die_type in dies:
        failed = {
            row.pattern_id
            for row in lot_rows
            if row.die_id == die_id and row.pattern_failed == 1
        }
        for pattern_id in failed:
            counts[pattern_id] += 1
            owners[pattern_id].append(die_id)
            if die_type == "FAIL":
                fail_counts[pattern_id] += 1
                fail_owners[pattern_id].append(die_id)
    unique: dict[str, list[int]] = defaultdict(list)
    for pattern_id, die_ids in owners.items():
        if len(die_ids) == 1:
            unique[die_ids[0]].append(pattern_id)
    fail_unique: dict[str, list[int]] = defaultdict(list)
    for pattern_id, die_ids in fail_owners.items():
        if len(die_ids) == 1:
            fail_unique[die_ids[0]].append(pattern_id)
    return LotSummary(
        lot_id=lot_id,
        total_dies=len(dies),
        good_dies=sum(1 for _lot, _die, die_type in dies if die_type == "GOOD"),
        fail_dies=sum(1 for _lot, _die, die_type in dies if die_type == "FAIL"),
        pattern_failure_counts=dict(sorted(counts.items())),
        repeated_pattern_ids=tuple(sorted(pid for pid, count in counts.items() if count >= 2)),
        patterns_unique_within_lot={
            die_id: tuple(sorted(pattern_ids)) for die_id, pattern_ids in sorted(unique.items())
        },
        fail_class_repeated_pattern_ids=tuple(
            sorted(pid for pid, count in fail_counts.items() if count >= 2)
        ),
        fail_class_patterns_unique_within_lot={
            die_id: tuple(sorted(pattern_ids))
            for die_id, pattern_ids in sorted(fail_unique.items())
        },
    )


def _pattern_span(
    rows: list[PatternRow],
) -> tuple[dict[int, set[str]], dict[int, list[tuple[str, str]]]]:
    lots_by_pattern: dict[int, set[str]] = defaultdict(set)
    dies_by_pattern: dict[int, list[tuple[str, str]]] = defaultdict(list)
    for row in rows:
        if row.pattern_failed != 1:
            continue
        lots_by_pattern[row.pattern_id].add(row.lot_id)
        dies_by_pattern[row.pattern_id].append((row.lot_id, row.die_id))
    return lots_by_pattern, dies_by_pattern


def _multi_and_unique(
    lots_by_pattern: dict[int, set[str]],
    dies_by_pattern: dict[int, list[tuple[str, str]]],
) -> tuple[tuple[int, ...], tuple[tuple[int, str, str], ...]]:
    multi = tuple(sorted(pid for pid, lots in lots_by_pattern.items() if len(lots) >= 2))
    unique = tuple(
        sorted(
            (pattern_id, owners[0][0], owners[0][1])
            for pattern_id, owners in dies_by_pattern.items()
            if len(owners) == 1
        )
    )
    return multi, unique


def summarize_dataset(rows: list[PatternRow]) -> DatasetPatternStats:
    lots_by_pattern, dies_by_pattern = _pattern_span(rows)
    multi, unique = _multi_and_unique(lots_by_pattern, dies_by_pattern)
    fail_lots, fail_dies = _pattern_span([row for row in rows if row.die_type == "FAIL"])
    fail_multi, fail_unique = _multi_and_unique(fail_lots, fail_dies)
    return DatasetPatternStats(
        patterns_failing_in_multiple_lots=multi,
        lot_count_by_pattern={
            pattern_id: len(lots) for pattern_id, lots in sorted(lots_by_pattern.items())
        },
        patterns_unique_to_one_die=unique,
        fail_class_patterns_failing_in_multiple_lots=fail_multi,
        fail_class_patterns_unique_to_one_die=fail_unique,
    )


def frequency_rows(rows: list[PatternRow]) -> list[dict[str, object]]:
    """Descriptive frequencies. Not safe to join onto a prediction row."""

    grouped: dict[tuple[str, int], list[PatternRow]] = defaultdict(list)
    for row in rows:
        grouped[(row.lot_id, row.pattern_id)].append(row)
    output: list[dict[str, object]] = []
    for (lot_id, pattern_id), group in sorted(grouped.items()):
        failing = [row for row in group if row.pattern_failed == 1]
        fail_class = [row for row in failing if row.die_type == "FAIL"]
        die_count = len(group)
        failing_count = len(failing)
        output.append(
            {
                "lot_id": lot_id,
                "pattern_id": pattern_id,
                "die_count": die_count,
                "failing_die_count": failing_count,
                "failing_fail_class_die_count": len(fail_class),
                "descriptive_frequency": f"{(failing_count / die_count) if die_count else 0:.12f}",
                "statistic_role": "descriptive_aggregate_not_a_model_feature",
            }
        )
    return output


def lot_csv_rows(summaries: list[LotSummary]) -> list[dict[str, object]]:
    return [
        {
            "lot_id": summary.lot_id,
            "total_dies": summary.total_dies,
            "good_dies": summary.good_dies,
            "fail_dies": summary.fail_dies,
            "repeated_failing_pattern_count": len(summary.repeated_pattern_ids),
            "repeated_failing_pattern_ids": "|".join(
                str(pattern_id) for pattern_id in summary.repeated_pattern_ids
            ),
            "fail_class_repeated_pattern_count": len(summary.fail_class_repeated_pattern_ids),
            "fail_class_repeated_pattern_ids": "|".join(
                str(pattern_id) for pattern_id in summary.fail_class_repeated_pattern_ids
            ),
        }
        for summary in summaries
    ]
