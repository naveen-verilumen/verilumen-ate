"""Simulator that reveals one selected pattern at a time.

The recommendation engine receives the compare summary for the pattern it
selected. The structured label stays on the oracle and is read only by the
evaluation harness after the selection.
"""

from __future__ import annotations

from recommendation.phase4_engine import AdaptiveRecommendationEngine
from recommendation.phase4_state import AdaptiveDieState, PatternReveal


class HiddenPatternOracle:
    """Evaluation-only store of one die's pattern outcomes."""

    def __init__(
        self,
        compare_fail: list[int],
        fail_records: list[int],
        total_records: list[int],
        vector_ids: list[tuple[int, ...]],
        hl_mismatch: list[int],
        lh_mismatch: list[int],
        structured_label: list[int],
    ) -> None:
        count = len(compare_fail)
        lengths = [
            len(fail_records),
            len(total_records),
            len(vector_ids),
            len(hl_mismatch),
            len(lh_mismatch),
            len(structured_label),
        ]
        if any(length != count for length in lengths):
            raise ValueError("oracle arrays must have one entry per pattern")
        self._compare_fail = [int(value) for value in compare_fail]
        self._fail_records = [int(value) for value in fail_records]
        self._total_records = [int(value) for value in total_records]
        self._vector_ids = list(vector_ids)
        self._hl = [int(value) for value in hl_mismatch]
        self._lh = [int(value) for value in lh_mismatch]
        self._structured_label = [int(value) for value in structured_label]
        self._revealed: set[int] = set()

    @property
    def pattern_count(self) -> int:
        return len(self._compare_fail)

    def reveal(self, pattern_id: int) -> PatternReveal:
        slot = int(pattern_id) - 1
        if not 0 <= slot < self.pattern_count:
            raise ValueError(f"pattern_id {pattern_id} is outside the die")
        if pattern_id in self._revealed:
            raise ValueError(f"pattern {pattern_id} was already revealed")
        self._revealed.add(int(pattern_id))
        failed = self._compare_fail[slot] == 1
        return PatternReveal(
            pattern_id=int(pattern_id),
            observed_result="FAIL" if failed else "PASS",
            fail_records=self._fail_records[slot],
            total_records=self._total_records[slot],
            failing_vector_ids=self._vector_ids[slot] if failed else (),
            hl_mismatch_count=self._hl[slot],
            lh_mismatch_count=self._lh[slot],
        )

    def label_for_evaluation(self, pattern_id: int) -> int:
        """Structured label for scoring a completed step. Not a model input."""
        return self._structured_label[int(pattern_id) - 1]


class AdaptiveSimulationSession:
    """Select, reveal, update, and re-rank. The engine never sees the oracle."""

    def __init__(
        self,
        lot_id: str,
        die_id: str,
        oracle: HiddenPatternOracle,
        engine: AdaptiveRecommendationEngine,
    ) -> None:
        self._oracle = oracle
        self.engine = engine
        self.state = AdaptiveDieState(
            lot_id=lot_id,
            die_id=die_id,
            pattern_count=oracle.pattern_count,
        )
        self._ranking = self.engine.recommend(self.state)

    def next_pattern(self) -> int:
        if not self._ranking:
            raise StopIteration("every pattern has been executed")
        return self._ranking[0]

    def observe_result(self) -> PatternReveal:
        return self._oracle.reveal(self.next_pattern())

    def update_state(self, reveal: PatternReveal) -> list[int]:
        ranking_before = list(self._ranking)
        if reveal.pattern_id != ranking_before[0]:
            raise ValueError("the reveal is not the pattern the session selected")
        self.state.record(reveal)
        self._ranking = self.engine.recommend(self.state)
        return ranking_before

    def get_recommendation(self) -> list[int]:
        return list(self._ranking)
