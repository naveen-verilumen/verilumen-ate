"""Current-die state for the Phase 6 recommendation agent.

The state stores only patterns that have already been executed and the
PASS/FAIL result revealed for each one. It has no field for ground truth,
future results, or structured labels.
"""

from __future__ import annotations

from recommendation.phase4_state import AdaptiveDieState, PatternReveal


class AgentDieState:
    """Observations available so far on the die being tested."""

    def __init__(self, die_id: str, lot_id: str | None, pattern_count: int) -> None:
        if pattern_count < 1:
            raise ValueError("pattern_count must be positive")
        self.die_id = str(die_id)
        self.lot_id = "" if lot_id is None else str(lot_id)
        self.pattern_count = int(pattern_count)
        self._inner = AdaptiveDieState(self.lot_id, self.die_id, self.pattern_count)

    @property
    def candidate_patterns(self) -> list[int]:
        return list(range(1, self.pattern_count + 1))

    @property
    def executed_patterns(self) -> list[int]:
        return self._inner.executed_patterns

    @property
    def unexecuted_patterns(self) -> list[int]:
        return self._inner.unexecuted_patterns

    @property
    def observed_results(self) -> dict[int, str]:
        return self._inner.observed_results

    @property
    def observed_pass_patterns(self) -> list[int]:
        return self._inner.observed_pass_patterns

    @property
    def observed_failure_patterns(self) -> list[int]:
        return self._inner.observed_failure_patterns

    @property
    def number_executed(self) -> int:
        return self._inner.number_executed

    @property
    def number_observed_passes(self) -> int:
        return self._inner.number_observed_passes

    @property
    def number_observed_failures(self) -> int:
        return self._inner.number_observed_failures

    @property
    def number_remaining(self) -> int:
        return self.pattern_count - self.number_executed

    def was_executed(self, pattern_id: int) -> bool:
        if not self._pattern_exists(pattern_id):
            return False
        return int(pattern_id) in self._inner.observed_results

    def remaining_patterns(self) -> list[int]:
        return self.unexecuted_patterns

    def observed_result(self, pattern_id: int) -> str | None:
        return self.observed_results.get(int(pattern_id))

    def validate_observation(self, pattern_id: int, result: str) -> None:
        if isinstance(pattern_id, bool) or not isinstance(pattern_id, int):
            raise ValueError("pattern_id must be an integer")
        if not self._pattern_exists(pattern_id):
            raise ValueError(f"pattern_id {pattern_id} is not a candidate pattern")
        if self.was_executed(pattern_id):
            raise ValueError(f"pattern {pattern_id} was already executed")
        if result not in {"PASS", "FAIL"}:
            raise ValueError("result must be PASS or FAIL")

    def record_observation(self, pattern_id: int, result: str) -> None:
        """Store one revealed compare result. Rejects a second result for the same pattern."""
        self.validate_observation(pattern_id, result)
        fail_records = 1 if result == "FAIL" else 0
        self._inner.record(
            PatternReveal(
                pattern_id=int(pattern_id),
                observed_result=result,
                fail_records=fail_records,
                total_records=1,
            )
        )

    def scoring_state(self) -> AdaptiveDieState:
        """State object consumed by the validated Phase 4 scorer."""
        return self._inner

    def public_dict(self) -> dict[str, object]:
        payload = self._inner.public_dict()
        payload["candidate_patterns"] = self.candidate_patterns
        payload["number_remaining"] = self.number_remaining
        return payload

    def _pattern_exists(self, pattern_id: int) -> bool:
        return isinstance(pattern_id, int) and not isinstance(pattern_id, bool) and 1 <= int(pattern_id) <= self.pattern_count
