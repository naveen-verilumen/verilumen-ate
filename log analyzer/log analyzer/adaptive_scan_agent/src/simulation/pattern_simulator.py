"""External test environment for the Phase 6 agent.

The simulator knows the generated PASS/FAIL result of each pattern. It reveals
only the pattern the caller executes. Hidden labels stay on the simulator and
are not arguments to the agent.
"""

from __future__ import annotations

from dataclasses import dataclass

from recommendation.recommender import AdaptivePatternAgent, PatternRecommendation


@dataclass(frozen=True)
class SimulatedStep:
    pattern_id: int
    result: str
    recommendation: PatternRecommendation


class PatternSimulator:
    """Reveal one selected pattern's compare result at a time."""

    def __init__(
        self,
        results: dict[int, str] | list[str],
        hidden_labels: dict[int, int] | list[int] | None = None,
    ) -> None:
        self._results = _result_map(results)
        self.hidden_labels = _label_map(hidden_labels, set(self._results))
        self._revealed: set[int] = set()

    @property
    def pattern_ids(self) -> list[int]:
        return sorted(self._results)

    def result_for(self, pattern_id: int) -> str:
        """Return the compare result for the pattern that is being executed now."""
        if pattern_id not in self._results:
            raise ValueError(f"pattern_id {pattern_id} is outside this die")
        if pattern_id in self._revealed:
            raise ValueError(f"pattern {pattern_id} was already revealed")
        self._revealed.add(int(pattern_id))
        return self._results[pattern_id]

    def run(self, agent: AdaptivePatternAgent, limit: int | None = None) -> list[SimulatedStep]:
        """Ask the agent for the next pattern, reveal that result, and repeat.

        ``limit`` stops early. The default runs until every candidate is executed.
        """
        if agent.state is None:
            raise RuntimeError("start_new_die before simulating")
        steps: list[SimulatedStep] = []
        budget = agent.state.pattern_count if limit is None else int(limit)
        if budget < 0:
            raise ValueError("limit must be non-negative")
        for _ in range(budget):
            if agent.state.number_remaining == 0:
                break
            recommendation = agent.recommend_next()
            result = self.result_for(recommendation.pattern_id)
            agent.observe(recommendation.pattern_id, result)
            steps.append(
                SimulatedStep(
                    pattern_id=recommendation.pattern_id,
                    result=result,
                    recommendation=recommendation,
                )
            )
        return steps


def _result_map(results: dict[int, str] | list[str]) -> dict[int, str]:
    if isinstance(results, dict):
        mapped = {int(pattern_id): value for pattern_id, value in results.items()}
    else:
        mapped = {index: value for index, value in enumerate(results, start=1)}
    if not mapped:
        raise ValueError("a simulated die needs at least one pattern result")
    for pattern_id, value in mapped.items():
        if value not in {"PASS", "FAIL"}:
            raise ValueError(f"pattern {pattern_id} result must be PASS or FAIL")
    expected = set(range(1, max(mapped) + 1))
    if set(mapped) != expected:
        raise ValueError("simulated results must cover pattern ids 1..N without gaps")
    return mapped


def _label_map(labels: dict[int, int] | list[int] | None, pattern_ids: set[int]) -> dict[int, int]:
    if labels is None:
        return {}
    if isinstance(labels, dict):
        mapped = {int(pattern_id): int(value) for pattern_id, value in labels.items()}
    else:
        mapped = {index: int(value) for index, value in enumerate(labels, start=1)}
    unknown = set(mapped) - pattern_ids
    if unknown:
        raise ValueError(f"hidden labels include patterns that are not on this die: {sorted(unknown)}")
    return mapped
