"""Aggregate compare records into one raw observation per die and pattern."""

from __future__ import annotations

from dataclasses import dataclass, field

from utils.config import DatasetContract

PATTERN_COLUMNS = (
    "lot_id",
    "die_id",
    "die_type",
    "pattern_id",
    "total_records",
    "pass_records",
    "fail_records",
    "failure_rate",
    "pattern_failed",
    "failing_vector_count",
    "failing_vector_ids",
    "first_failure_cycle",
    "last_failure_cycle",
    "HL_mismatch_count",
    "LH_mismatch_count",
)


@dataclass
class PatternAccumulator:
    """Running totals for one pattern. These are observations, not features."""

    total_records: int = 0
    pass_records: int = 0
    fail_records: int = 0
    hl_mismatch_count: int = 0
    lh_mismatch_count: int = 0
    failing_vectors: set[int] = field(default_factory=set)
    first_failure_cycle: int | None = None
    last_failure_cycle: int | None = None

    def observe(
        self,
        *,
        status: str,
        cycle: int,
        vector_id: int,
        expected_state: str,
        received_state: str,
    ) -> None:
        self.total_records += 1
        if status == "PASS":
            self.pass_records += 1
        elif status == "FAIL":
            self.fail_records += 1
            self.failing_vectors.add(vector_id)
            if self.first_failure_cycle is None or cycle < self.first_failure_cycle:
                self.first_failure_cycle = cycle
            if self.last_failure_cycle is None or cycle > self.last_failure_cycle:
                self.last_failure_cycle = cycle
        if expected_state == "H" and received_state == "L":
            self.hl_mismatch_count += 1
        elif expected_state == "L" and received_state == "H":
            self.lh_mismatch_count += 1


@dataclass(frozen=True)
class PatternRow:
    lot_id: str
    die_id: str
    die_type: str
    pattern_id: int
    total_records: int
    pass_records: int
    fail_records: int
    failure_rate: float | None
    pattern_failed: int
    failing_vector_count: int
    failing_vector_ids: tuple[int, ...]
    first_failure_cycle: int | None
    last_failure_cycle: int | None
    hl_mismatch_count: int
    lh_mismatch_count: int

    def as_csv_row(self) -> dict[str, object]:
        return {
            "lot_id": self.lot_id,
            "die_id": self.die_id,
            "die_type": self.die_type,
            "pattern_id": self.pattern_id,
            "total_records": self.total_records,
            "pass_records": self.pass_records,
            "fail_records": self.fail_records,
            "failure_rate": "" if self.failure_rate is None else f"{self.failure_rate:.12f}",
            "pattern_failed": self.pattern_failed,
            "failing_vector_count": self.failing_vector_count,
            "failing_vector_ids": "|".join(str(vector) for vector in self.failing_vector_ids),
            "first_failure_cycle": ""
            if self.first_failure_cycle is None
            else self.first_failure_cycle,
            "last_failure_cycle": ""
            if self.last_failure_cycle is None
            else self.last_failure_cycle,
            "HL_mismatch_count": self.hl_mismatch_count,
            "LH_mismatch_count": self.lh_mismatch_count,
        }


def finalize_pattern(
    accumulator: PatternAccumulator,
    *,
    lot_id: str,
    die_id: str,
    die_type: str,
    pattern_id: int,
) -> PatternRow:
    """Preserve the raw pattern observation.

    ``pattern_failed`` is 1 when at least one compare record has status FAIL.
    It is an observed result, not a model target and not a feature.
    """

    rate = None
    if accumulator.total_records:
        rate = accumulator.fail_records / accumulator.total_records
    vectors = tuple(sorted(accumulator.failing_vectors))
    return PatternRow(
        lot_id=lot_id,
        die_id=die_id,
        die_type=die_type,
        pattern_id=pattern_id,
        total_records=accumulator.total_records,
        pass_records=accumulator.pass_records,
        fail_records=accumulator.fail_records,
        failure_rate=rate,
        pattern_failed=1 if accumulator.fail_records else 0,
        failing_vector_count=len(vectors),
        failing_vector_ids=vectors,
        first_failure_cycle=accumulator.first_failure_cycle,
        last_failure_cycle=accumulator.last_failure_cycle,
        hl_mismatch_count=accumulator.hl_mismatch_count,
        lh_mismatch_count=accumulator.lh_mismatch_count,
    )


def finalize_patterns(
    accumulators: list[PatternAccumulator],
    *,
    lot_id: str,
    die_id: str,
    die_type: str,
    contract: DatasetContract,
) -> list[PatternRow]:
    return [
        finalize_pattern(
            accumulators[pattern_id],
            lot_id=lot_id,
            die_id=die_id,
            die_type=die_type,
            pattern_id=pattern_id,
        )
        for pattern_id in range(1, contract.patterns_per_die + 1)
    ]
