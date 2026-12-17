"""Historical Failure Analysis and Ranking (M6)."""

import json
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional

from .config import HistoricalRankerConfig


@dataclass(frozen=True)
class RankedEntity:
    """Aggregated historical stats and rank for a pattern or STIL file."""

    entity_id: str
    entity_type: str  # "PATTERN" | "STIL_FILE"
    executions: int
    passes: int
    failures: int
    raw_failure_rate: float
    smoothed_failure_rate: float
    rank: int


@dataclass(frozen=True)
class HistoricalRankingReport:
    """Complete historical ranking output for one execution mode."""

    execution_mode: str
    dies_included: int
    alpha: float
    beta: float
    pattern_rankings: tuple[RankedEntity, ...]
    stil_file_rankings: tuple[RankedEntity, ...]


class HistoricalRanker:
    """Ranks patterns and STIL files by Beta-smoothed historical failure rate."""

    def __init__(self, config: HistoricalRankerConfig | None = None) -> None:
        self.config = config or HistoricalRankerConfig()
        self.config.validate()

    def _compute_rankings(
        self,
        stats: Dict[str, List[int]],
        entity_type: str,
    ) -> tuple[RankedEntity, ...]:
        alpha = self.config.alpha
        beta = self.config.beta
        items: List[RankedEntity] = []

        for entity_id, (passes, failures) in stats.items():
            executions = passes + failures
            raw_rate = (failures / executions) if executions > 0 else 0.0
            smoothed = (failures + alpha) / (executions + alpha + beta)
            items.append(
                RankedEntity(
                    entity_id=entity_id,
                    entity_type=entity_type,
                    executions=executions,
                    passes=passes,
                    failures=failures,
                    raw_failure_rate=round(raw_rate, 6),
                    smoothed_failure_rate=round(smoothed, 6),
                    rank=0,
                )
            )

        # Deterministic tie-breaking: smoothed rate desc, failures desc, entity_id asc
        items.sort(key=lambda x: (-x.smoothed_failure_rate, -x.failures, x.entity_id))
        return tuple(
            RankedEntity(
                entity_id=item.entity_id,
                entity_type=item.entity_type,
                executions=item.executions,
                passes=item.passes,
                failures=item.failures,
                raw_failure_rate=item.raw_failure_rate,
                smoothed_failure_rate=item.smoothed_failure_rate,
                rank=idx + 1,
            )
            for idx, item in enumerate(items)
        )

    def rank_from_execution_results(
        self,
        execution_results_path: Path,
        output_path: Optional[Path] = None,
        max_dies: Optional[int] = None,
    ) -> HistoricalRankingReport:
        """Aggregate PASS/FAIL counts (excluding UNKNOWN) and rank independently."""
        data = json.loads(execution_results_path.read_text(encoding="utf-8"))
        dies = data["dies"][:max_dies] if max_dies is not None else data["dies"]

        pattern_stats: Dict[str, List[int]] = defaultdict(lambda: [0, 0])
        stil_stats: Dict[str, List[int]] = defaultdict(lambda: [0, 0])

        for die in dies:
            for pat in die["patterns"]:
                res = pat["execution_result"]
                if res == "UNKNOWN":
                    continue
                idx = 0 if res == "PASS" else 1
                pattern_stats[pat["pattern_id"]][idx] += 1
                stil_stats[pat["stil_file"]][idx] += 1

        report = HistoricalRankingReport(
            execution_mode=data["execution_mode"],
            dies_included=len(dies),
            alpha=self.config.alpha,
            beta=self.config.beta,
            pattern_rankings=self._compute_rankings(pattern_stats, "PATTERN"),
            stil_file_rankings=self._compute_rankings(stil_stats, "STIL_FILE"),
        )

        if output_path is not None:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json.dumps(asdict(report), indent=2), encoding="utf-8")

        return report
