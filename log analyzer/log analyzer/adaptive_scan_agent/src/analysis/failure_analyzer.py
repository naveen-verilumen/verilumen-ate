"""Failure summaries derived from pattern observations."""

from __future__ import annotations

from analysis.pattern_analyzer import PatternRow


def failing_pattern_ids(rows: list[PatternRow]) -> list[int]:
    return [row.pattern_id for row in rows if row.pattern_failed == 1]


def failure_distribution(rows: list[PatternRow]) -> dict[int, int]:
    """Fail-record counts for every pattern, including zeros."""

    return {row.pattern_id: row.fail_records for row in rows}


def patterns_failing_by_vector(rows: list[PatternRow]) -> dict[int, int]:
    counts: dict[int, int] = {}
    for row in rows:
        for vector_id in row.failing_vector_ids:
            counts[vector_id] = counts.get(vector_id, 0) + 1
    return dict(sorted(counts.items()))
