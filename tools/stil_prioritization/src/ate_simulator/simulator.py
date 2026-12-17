"""Synthetic ATE Execution Simulator (M3)."""

import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional

from stil_generator.config import StilGeneratorConfig

from .config import AteSimulatorConfig


@dataclass(frozen=True)
class FailureEvidence:
    """Observed failure evidence for a failing pattern."""

    cycle: int
    vector: int
    repeat: int
    pin_name: str
    channel: str
    expected: str
    actual: str
    pin_state: str = "FAIL"


@dataclass(frozen=True)
class PatternExecutionResult:
    """Execution result for a single pattern on a die."""

    pattern_id: str
    global_index: int
    stil_file: str
    execution_result: str  # "PASS" | "FAIL" | "UNKNOWN"
    failure_evidence: tuple[FailureEvidence, ...]


@dataclass(frozen=True)
class DieExecutionResult:
    """Complete execution trace for a single die."""

    die_id: str
    execution_mode: str
    overall_result: str  # "PASS" | "FAIL"
    executed_patterns: int
    first_failing_pattern: Optional[str]
    total_execution_time_s: float
    patterns: tuple[PatternExecutionResult, ...]


class SyntheticAteSimulator:
    """Simulates ATE execution in Characterization or Production mode."""

    def __init__(
        self,
        config: AteSimulatorConfig | None = None,
        stil_config: StilGeneratorConfig | None = None,
    ) -> None:
        self.config = config or AteSimulatorConfig()
        self.config.validate()
        self.stil_config = stil_config or StilGeneratorConfig(seed=self.config.seed)
        self.stil_config.validate()

    def _reconstruct_pattern_schedule(self, die_id: str) -> List[tuple[str, str, int, int, int]]:
        """Return ordered (stil_file, pattern_id, global_index, vector_count, cycle_count)."""
        rng = random.Random(f"{self.stil_config.seed}:{die_id}")
        per_type = self.stil_config.patterns_per_file // len(self.stil_config.pattern_types)
        by_file: Dict[int, List[tuple[str, str, int, int, int]]] = {}

        for file_idx in range(self.stil_config.files_per_die):
            stil_file = f"STIL_{file_idx + 1:03d}.stil"
            type_schedule = []
            for ptype in self.stil_config.pattern_types:
                type_schedule.extend([ptype] * per_type)
            rng.shuffle(type_schedule)

            file_items: List[tuple[str, str, int, int, int]] = []
            for local_idx in range(self.stil_config.patterns_per_file):
                global_idx = file_idx * self.stil_config.patterns_per_file + local_idx
                ptype = type_schedule[local_idx]
                vec_count = rng.randint(*ptype.vector_range)
                cpv = rng.uniform(*ptype.cycle_per_vector_range)
                cyc_count = max(vec_count, int(round(vec_count * cpv)))
                pat_id = f"{ptype.prefix}_{global_idx:04d}"
                file_items.append((stil_file, pat_id, global_idx, vec_count, cyc_count))
            by_file[file_idx] = file_items

        # Deterministically vary STIL file execution order per die
        order_rng = random.Random(f"{self.config.seed}:order:{die_id}")
        file_order = list(range(self.stil_config.files_per_die))
        order_rng.shuffle(file_order)

        schedule_out: List[tuple[str, str, int, int, int]] = []
        for f_idx in file_order:
            schedule_out.extend(by_file[f_idx])
        return schedule_out

    def _generate_evidence(
        self,
        rng: random.Random,
        vec_count: int,
        cyc_count: int,
        target_pins: List[str],
    ) -> tuple[FailureEvidence, ...]:
        pin_name = rng.choice(target_pins)
        channel = self.config.pin_channels.get(pin_name, "105.0")
        vector = rng.randint(1, vec_count)
        cycle = rng.randint(vector, max(vector, cyc_count))
        expected = rng.choice(["H", "L"])
        actual = "L" if expected == "H" else "H"
        return (
            FailureEvidence(
                cycle=cycle,
                vector=vector,
                repeat=self.config.default_repeat,
                pin_name=pin_name,
                channel=channel,
                expected=expected,
                actual=actual,
                pin_state="FAIL",
            ),
        )

    def simulate_from_ground_truth(
        self,
        ground_truth_path: Path,
        output_path: Path | None = None,
    ) -> List[DieExecutionResult]:
        """Run ATE simulation for all dies in defect_ground_truth.json."""
        gt_data = json.loads(ground_truth_path.read_text(encoding="utf-8"))
        dies = gt_data["dies"]
        results: List[DieExecutionResult] = []
        stop_on_fail = self.config.execution_mode == "PRODUCTION"

        for die in dies:
            die_id = die["die_id"]
            rng = random.Random(f"{self.config.seed}:ate:{die_id}")
            affected_map: Dict[str, List[str]] = {
                ap["pattern_id"]: ap["target_pins"] for ap in die["affected_patterns"]
            }

            schedule = self._reconstruct_pattern_schedule(die_id)
            pat_results: List[PatternExecutionResult] = []
            stopped = False
            executed_count = 0
            first_fail: Optional[str] = None

            for stil_file, pat_id, global_idx, vec_count, cyc_count in schedule:
                if stopped:
                    pat_results.append(
                        PatternExecutionResult(
                            pattern_id=pat_id,
                            global_index=global_idx,
                            stil_file=stil_file,
                            execution_result="UNKNOWN",
                            failure_evidence=(),
                        )
                    )
                    continue

                executed_count += 1
                if pat_id in affected_map:
                    evidence = self._generate_evidence(
                        rng, vec_count, cyc_count, affected_map[pat_id]
                    )
                    pat_results.append(
                        PatternExecutionResult(
                            pattern_id=pat_id,
                            global_index=global_idx,
                            stil_file=stil_file,
                            execution_result="FAIL",
                            failure_evidence=evidence,
                        )
                    )
                    if first_fail is None:
                        first_fail = pat_id
                    if stop_on_fail:
                        stopped = True
                else:
                    pat_results.append(
                        PatternExecutionResult(
                            pattern_id=pat_id,
                            global_index=global_idx,
                            stil_file=stil_file,
                            execution_result="PASS",
                            failure_evidence=(),
                        )
                    )

            overall = "FAIL" if first_fail is not None else "PASS"
            exec_time = round(executed_count * self.config.time_per_pattern_s, 3)
            results.append(
                DieExecutionResult(
                    die_id=die_id,
                    execution_mode=self.config.execution_mode,
                    overall_result=overall,
                    executed_patterns=executed_count,
                    first_failing_pattern=first_fail,
                    total_execution_time_s=exec_time,
                    patterns=tuple(pat_results),
                )
            )

        if output_path is not None:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "seed": self.config.seed,
                "execution_mode": self.config.execution_mode,
                "total_dies": len(results),
                "dies": [asdict(r) for r in results],
            }
            output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        return results
