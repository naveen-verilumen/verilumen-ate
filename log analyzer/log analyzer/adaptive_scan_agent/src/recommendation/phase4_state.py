"""Current-die evidence for adaptive re-ranking.

The state stores only patterns that have been executed. It has no field for
future structured labels or unexecuted outcomes.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class PatternReveal:
    """Compare summary revealed after one selected pattern runs.

    ``observed_result`` is PASS when the pattern had zero FAIL compares and
    FAIL otherwise. That is the compare observation, not the structured label.
    """

    pattern_id: int
    observed_result: str
    fail_records: int
    total_records: int
    failing_vector_ids: tuple[int, ...] = ()
    hl_mismatch_count: int = 0
    lh_mismatch_count: int = 0

    def __post_init__(self) -> None:
        if self.observed_result not in {"PASS", "FAIL"}:
            raise ValueError("observed_result must be PASS or FAIL")
        failed = self.fail_records > 0
        if failed != (self.observed_result == "FAIL"):
            raise ValueError("observed_result does not match fail_records")


@dataclass
class AdaptiveDieState:
    """Evidence collected on the die currently being tested."""

    lot_id: str
    die_id: str
    pattern_count: int = 200
    _executed: dict[int, PatternReveal] = field(default_factory=dict)

    def record(self, reveal: PatternReveal) -> None:
        pattern_id = int(reveal.pattern_id)
        if not 1 <= pattern_id <= self.pattern_count:
            raise ValueError(f"pattern_id {pattern_id} is outside 1..{self.pattern_count}")
        if pattern_id in self._executed:
            raise ValueError(f"pattern {pattern_id} was already executed")
        self._executed[pattern_id] = reveal

    @property
    def executed_patterns(self) -> list[int]:
        return sorted(self._executed)

    @property
    def unexecuted_patterns(self) -> list[int]:
        done = self._executed
        return [pattern_id for pattern_id in range(1, self.pattern_count + 1) if pattern_id not in done]

    @property
    def observed_results(self) -> dict[int, str]:
        return {pattern_id: reveal.observed_result for pattern_id, reveal in self._executed.items()}

    @property
    def observed_failure_patterns(self) -> list[int]:
        return sorted(
            pattern_id for pattern_id, reveal in self._executed.items() if reveal.observed_result == "FAIL"
        )

    @property
    def observed_pass_patterns(self) -> list[int]:
        return sorted(
            pattern_id for pattern_id, reveal in self._executed.items() if reveal.observed_result == "PASS"
        )

    @property
    def number_executed(self) -> int:
        return len(self._executed)

    @property
    def number_observed_failures(self) -> int:
        return len(self.observed_failure_patterns)

    @property
    def number_observed_passes(self) -> int:
        return len(self.observed_pass_patterns)

    @property
    def observed_compare_failure_rate(self) -> float:
        total = sum(reveal.total_records for reveal in self._executed.values())
        if total <= 0:
            return 0.0
        failed = sum(reveal.fail_records for reveal in self._executed.values())
        return failed / total

    @property
    def observed_failing_vector_ids(self) -> tuple[int, ...]:
        found: set[int] = set()
        for reveal in self._executed.values():
            if reveal.observed_result == "FAIL":
                found.update(reveal.failing_vector_ids)
        return tuple(sorted(found))

    def observation_counts(self) -> tuple[list[float], list[float], int]:
        """Binary compare-fail and compare-pass indicators, plus the OR of failing vector bits."""
        fail = [0.0] * self.pattern_count
        passed = [0.0] * self.pattern_count
        bits = 0
        for pattern_id, reveal in self._executed.items():
            slot = pattern_id - 1
            if reveal.observed_result == "FAIL":
                fail[slot] = 1.0
                for vector_id in reveal.failing_vector_ids:
                    bits |= 1 << (vector_id - 1)
            else:
                passed[slot] = 1.0
        return fail, passed, bits

    def public_dict(self) -> dict[str, object]:
        return {
            "lot_id": self.lot_id,
            "die_id": self.die_id,
            "executed_patterns": self.executed_patterns,
            "unexecuted_patterns": self.unexecuted_patterns,
            "observed_results": {str(key): value for key, value in sorted(self.observed_results.items())},
            "observed_failure_patterns": self.observed_failure_patterns,
            "observed_pass_patterns": self.observed_pass_patterns,
            "number_executed": self.number_executed,
            "number_observed_failures": self.number_observed_failures,
            "number_observed_passes": self.number_observed_passes,
            "observed_compare_failure_rate": self.observed_compare_failure_rate,
            "observed_failing_vector_ids": list(self.observed_failing_vector_ids),
        }
