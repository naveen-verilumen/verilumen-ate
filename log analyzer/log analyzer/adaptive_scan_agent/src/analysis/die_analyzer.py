"""Die-level summaries computed from pattern observations."""

from __future__ import annotations

from dataclasses import dataclass

from analysis.failure_analyzer import (
    failing_pattern_ids,
    failure_distribution,
    patterns_failing_by_vector,
)
from analysis.pattern_analyzer import PatternRow


@dataclass(frozen=True)
class DieSummary:
    lot_id: str
    die_id: str
    die_type: str
    total_patterns: int
    failing_pattern_count: int
    non_failing_pattern_count: int
    total_pass_records: int
    total_fail_records: int
    compare_failure_rate: float | None
    failing_pattern_ids: tuple[int, ...]
    failure_distribution: dict[int, int]
    patterns_failing_by_vector: dict[int, int]
    fail_records_by_vector: dict[int, int]

    def as_csv_row(self) -> dict[str, object]:
        rate = "" if self.compare_failure_rate is None else f"{self.compare_failure_rate:.12f}"
        return {
            "lot_id": self.lot_id,
            "die_id": self.die_id,
            "die_type": self.die_type,
            "total_patterns": self.total_patterns,
            "failing_patterns": self.failing_pattern_count,
            "non_failing_patterns": self.non_failing_pattern_count,
            "total_pass_records": self.total_pass_records,
            "total_fail_records": self.total_fail_records,
            "compare_failure_rate": rate,
            "failing_pattern_ids": "|".join(str(pattern) for pattern in self.failing_pattern_ids),
        }


def summarize_die(
    rows: list[PatternRow],
    *,
    fail_records_by_vector: dict[int, int] | None = None,
) -> DieSummary:
    if not rows:
        raise ValueError("Cannot summarize a die with no pattern rows")
    lot_ids = {row.lot_id for row in rows}
    die_ids = {row.die_id for row in rows}
    die_types = {row.die_type for row in rows}
    if len(lot_ids) != 1 or len(die_ids) != 1 or len(die_types) != 1:
        raise ValueError("Pattern rows for a die summary must belong to one die")

    ordered = sorted(rows, key=lambda row: row.pattern_id)
    failing = tuple(failing_pattern_ids(ordered))
    total_pass = sum(row.pass_records for row in ordered)
    total_fail = sum(row.fail_records for row in ordered)
    total_records = total_pass + total_fail
    rate = None if total_records == 0 else total_fail / total_records
    sample = ordered[0]
    return DieSummary(
        lot_id=sample.lot_id,
        die_id=sample.die_id,
        die_type=sample.die_type,
        total_patterns=len(ordered),
        failing_pattern_count=len(failing),
        non_failing_pattern_count=len(ordered) - len(failing),
        total_pass_records=total_pass,
        total_fail_records=total_fail,
        compare_failure_rate=rate,
        failing_pattern_ids=failing,
        failure_distribution=failure_distribution(ordered),
        patterns_failing_by_vector=patterns_failing_by_vector(ordered),
        fail_records_by_vector=dict(sorted((fail_records_by_vector or {}).items())),
    )
