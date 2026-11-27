"""Dataset contract and project paths."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml

from ml.dataset_paths import RAW_ROOT_ENV, reject_obsolete_junction


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class DatasetContract:
    """Geometry and inventory rules used to validate scan logs.

    Cycle layout discovered from the logs:
    pattern ``p`` starts at cycle ``(p - 1) * cycle_stride + 1`` and then
    holds ``vectors_per_pattern * records_per_vector`` contiguous cycles.
    """

    patterns_per_die: int
    vectors_per_pattern: int
    records_per_vector: int
    cycle_stride: int
    allowed_states: tuple[str, ...] = ("H", "L")
    allowed_statuses: tuple[str, ...] = ("PASS", "FAIL")
    footer_line: str = (
        "[message:10:ScanTestLong] Executing test suite done: Main.Scan.ScanTestLong"
    )
    pattern_prefix: str = "patterns.pat_scan_"
    fail_die_failing_patterns: int | None = 35
    expected_lots: int | None = None
    expected_dies: int | None = None
    expected_good_dies: int | None = None
    expected_fail_dies: int | None = None
    dies_per_lot: int | None = None
    good_dies_per_lot: int | None = None
    fail_dies_per_lot: int | None = None
    expected_lot_names: tuple[str, ...] = ()
    max_issues_per_log: int = 40

    def __post_init__(self) -> None:
        if self.patterns_per_die < 1:
            raise ValueError("patterns_per_die must be positive")
        if self.vectors_per_pattern < 1:
            raise ValueError("vectors_per_pattern must be positive")
        if self.records_per_vector < 1:
            raise ValueError("records_per_vector must be positive")
        if self.cycle_stride < self.records_per_pattern:
            raise ValueError(
                "cycle_stride must be at least the number of records per pattern "
                "so pattern cycle blocks do not overlap"
            )
        if self.fail_die_failing_patterns is not None:
            if not 0 <= self.fail_die_failing_patterns <= self.patterns_per_die:
                raise ValueError("fail_die_failing_patterns is outside 0..patterns_per_die")

    @property
    def records_per_pattern(self) -> int:
        return self.vectors_per_pattern * self.records_per_vector

    @property
    def records_per_log(self) -> int:
        return self.patterns_per_die * self.records_per_pattern

    @property
    def non_failing_patterns_on_fail_die(self) -> int | None:
        if self.fail_die_failing_patterns is None:
            return None
        return self.patterns_per_die - self.fail_die_failing_patterns


def load_dataset_config(config_path: Path | None = None) -> tuple[DatasetContract, Path]:
    root = project_root()
    path = config_path or (root / "configs" / "dataset.yaml")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    geometry = raw["geometry"]
    inventory = raw["inventory"]
    fail_rules = raw["fail_die_rules"]
    contract = DatasetContract(
        patterns_per_die=int(geometry["patterns_per_die"]),
        vectors_per_pattern=int(geometry["vectors_per_pattern"]),
        records_per_vector=int(geometry["records_per_vector"]),
        cycle_stride=int(geometry["cycle_stride"]),
        allowed_states=tuple(raw["allowed_states"]),
        allowed_statuses=tuple(raw["allowed_statuses"]),
        footer_line=str(raw["footer_line"]),
        pattern_prefix=str(raw["pattern_prefix"]),
        fail_die_failing_patterns=int(fail_rules["failing_patterns"]),
        expected_lots=int(inventory["lots"]),
        expected_dies=int(inventory["dies"]),
        expected_good_dies=int(inventory["good_dies"]),
        expected_fail_dies=int(inventory["fail_dies"]),
        dies_per_lot=int(inventory["dies_per_lot"]),
        good_dies_per_lot=int(inventory["good_dies_per_lot"]),
        fail_dies_per_lot=int(inventory["fail_dies_per_lot"]),
        expected_lot_names=tuple(inventory["lot_names"]),
    )
    configured_rate = float(fail_rules["failing_pattern_rate"])
    actual_rate = contract.fail_die_failing_patterns / contract.patterns_per_die
    if abs(configured_rate - actual_rate) > 1e-12:
        raise ValueError(
            "failing_pattern_rate does not match failing_patterns / patterns_per_die"
        )
    if contract.non_failing_patterns_on_fail_die != int(fail_rules["non_failing_patterns"]):
        raise ValueError("non_failing_patterns does not match the geometry")
    override = os.environ.get(RAW_ROOT_ENV)
    configured = override or str(raw["raw_root"])
    candidate = Path(configured)
    if not candidate.is_absolute():
        candidate = root / candidate
    reject_obsolete_junction(candidate)
    return contract, candidate.resolve()
