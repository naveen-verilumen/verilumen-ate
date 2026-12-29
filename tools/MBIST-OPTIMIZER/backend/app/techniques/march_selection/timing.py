"""Verified March timing for three candidates under Model A (Unified Controller Model).

MATS+, March C-, and March SS use the project's verified two-background,
sequential-port synthetic timing formulas. This status indicates validation
against the project's approved convention, not physical silicon measurement.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.schemas import (
    MarchAlgorithmTiming,
    MarchMemoryAlgorithmResult,
    MarchMemoryTimingExample,
    MarchTimingCatalog,
    MarchTraversalCounts,
)

MATS_PLUS_OPERATIONS_PER_ADDRESS = 5
MARCH_C_MINUS_OPERATIONS_PER_ADDRESS = 10
MARCH_SS_OPERATIONS_PER_ADDRESS = 22
UNIFIED_BACKGROUNDS = 2
MARCH_SS_BACKGROUNDS = UNIFIED_BACKGROUNDS


@dataclass(frozen=True)
class _Algorithm:
    algorithm_id: str
    name: str
    operations_per_address: int
    reads_per_address: int
    writes_per_address: int
    ascending: int
    descending: int
    either: int
    per_background: bool
    timing_status: str

    @property
    def full_traversals(self) -> int:
        return self.ascending + self.descending + self.either


_ALGORITHMS = (
    _Algorithm("MATS+", "MATS+", 5, 2, 3, 1, 1, 1, True, "verified_for_this_project"),
    _Algorithm("MarchC-", "March C-", 10, 5, 5, 2, 2, 2, True, "verified_for_this_project"),
    _Algorithm("MarchSS", "March SS", 22, 13, 9, 2, 2, 2, True, "verified_for_this_project"),
)
_BY_ID = {item.algorithm_id: item for item in _ALGORITHMS}


def mats_plus_cycles(words: int, ports: int) -> int:
    """Project MATS+ cycle count (5 * words * 2 * ports)."""
    if words < 1 or ports < 1:
        raise ValueError("words and ports must be positive.")
    return MATS_PLUS_OPERATIONS_PER_ADDRESS * words * UNIFIED_BACKGROUNDS * ports


def march_c_minus_cycles(words: int, ports: int) -> int:
    """Project March C- cycle count (10 * words * 2 * ports)."""
    if words < 1 or ports < 1:
        raise ValueError("words and ports must be positive.")
    return MARCH_C_MINUS_OPERATIONS_PER_ADDRESS * words * UNIFIED_BACKGROUNDS * ports


def march_ss_cycles(words: int, ports: int) -> int:
    """Project March SS cycle count. Width is intentionally not an argument."""
    if words < 1 or ports < 1:
        raise ValueError("words and ports must be positive.")
    return MARCH_SS_OPERATIONS_PER_ADDRESS * words * MARCH_SS_BACKGROUNDS * ports


def mats_plus_time_us(words: int, ports: int, test_clock_mhz: float) -> float:
    """Microseconds. One counted cycle is one period of test_clock_mhz."""
    if test_clock_mhz <= 0:
        raise ValueError("test_clock_mhz must be positive.")
    return round(mats_plus_cycles(words, ports) / float(test_clock_mhz), 2)


def march_c_minus_time_us(words: int, ports: int, test_clock_mhz: float) -> float:
    """Microseconds. One counted cycle is one period of test_clock_mhz."""
    if test_clock_mhz <= 0:
        raise ValueError("test_clock_mhz must be positive.")
    return round(march_c_minus_cycles(words, ports) / float(test_clock_mhz), 2)


def march_ss_time_us(words: int, ports: int, test_clock_mhz: float) -> float:
    """Microseconds. One counted cycle is one period of test_clock_mhz."""
    if test_clock_mhz <= 0:
        raise ValueError("test_clock_mhz must be positive.")
    return round(march_ss_cycles(words, ports) / float(test_clock_mhz), 2)


def logical_operations(algorithm_id: str, words: int) -> int:
    algorithm = _require(algorithm_id)
    if words < 1:
        raise ValueError("words must be positive.")
    return algorithm.operations_per_address * words


def evaluate_algorithm(algorithm_id: str, words: int, ports: int, test_clock_mhz: float) -> MarchMemoryAlgorithmResult:
    algorithm = _require(algorithm_id)
    operations = logical_operations(algorithm_id, words)
    reads = algorithm.reads_per_address * words
    writes = algorithm.writes_per_address * words
    if algorithm.timing_status != "verified_for_this_project":
        return MarchMemoryAlgorithmResult(
            algorithm_id=algorithm.algorithm_id,
            logical_operations=operations,
            reads=reads,
            writes=writes,
            cycles=None,
            execution_time_us=None,
            timing_status="blocked",
        )
    if algorithm.algorithm_id == "MATS+":
        cycles = mats_plus_cycles(words, ports)
        time_us = mats_plus_time_us(words, ports, test_clock_mhz)
    elif algorithm.algorithm_id == "MarchC-":
        cycles = march_c_minus_cycles(words, ports)
        time_us = march_c_minus_time_us(words, ports, test_clock_mhz)
    elif algorithm.algorithm_id == "MarchSS":
        cycles = march_ss_cycles(words, ports)
        time_us = march_ss_time_us(words, ports, test_clock_mhz)
    else:
        raise ValueError(f"No cycle formula for verified algorithm: {algorithm.algorithm_id}")
    return MarchMemoryAlgorithmResult(
        algorithm_id=algorithm.algorithm_id,
        logical_operations=operations,
        reads=reads,
        writes=writes,
        cycles=cycles,
        execution_time_us=time_us,
        timing_status="verified_for_this_project",
    )


def inventory_march_ss_agreement(memories: pd.DataFrame) -> tuple[int, int, float]:
    cycles = march_ss_cycles_frame(memories)
    times = (cycles / memories["test_clock_mhz"]).round(2)
    cycle_ok = memories["march_ss_cycles"].to_numpy() == cycles.to_numpy()
    time_error = (memories["march_ss_time_us"] - times).abs()
    time_ok = np.isclose(memories["march_ss_time_us"], times, rtol=0, atol=0.001)
    matched = int((cycle_ok & time_ok).sum())
    max_error = float(time_error.max()) if len(memories) else 0.0
    return int(len(memories)), matched, max_error


def width_changes_cycle_count(memories: pd.DataFrame) -> bool:
    grouped = memories.groupby(["words", "ports", "test_clock_mhz"], sort=False)["march_ss_cycles"].nunique()
    return bool((grouped > 1).any())


def build_march_timing_catalog(memories: pd.DataFrame) -> MarchTimingCatalog:
    rows, matched, max_error = inventory_march_ss_agreement(memories)
    return MarchTimingCatalog(
        algorithms=[_catalog_entry(item) for item in _ALGORITHMS],
        rows_checked=rows,
        rows_matched=matched,
        max_abs_time_error_us=max_error,
        width_changes_cycle_count=width_changes_cycle_count(memories),
        examples=[_example_row(row) for row in _example_frame(memories).itertuples(index=False)],
        limitations=[
            "Logical operation counts are not clock cycles and are not execution times.",
            "MATS+, March C-, and March SS use the project's verified two-background, serial-port timing model (Model A).",
            "verified_for_this_project means validated against the approved synthetic project convention, not measured on physical hardware.",
            "ports is the generator's port-pass count. It is not a concurrent two-port schedule.",
            "width_bits does not enter the cycle count.",
            "Execution times are project synthetic formulas. They are not measured ATE or hardware timings.",
            "March LR and March C- plus read-disturb are excluded.",
        ],
    )


def march_ss_cycles_frame(memories: pd.DataFrame) -> pd.Series:
    return MARCH_SS_OPERATIONS_PER_ADDRESS * memories["words"] * MARCH_SS_BACKGROUNDS * memories["ports"]


def _require(algorithm_id: str) -> _Algorithm:
    try:
        return _BY_ID[algorithm_id]
    except KeyError as exc:
        raise KeyError(f"Unknown March timing candidate: {algorithm_id}") from exc


def _catalog_entry(algorithm: _Algorithm) -> MarchAlgorithmTiming:
    suffix = " per background" if algorithm.per_background else ""
    verified = algorithm.timing_status == "verified_for_this_project"
    cycle_eq = f"{algorithm.operations_per_address} * words * 2 * ports" if verified else None
    time_eq = (
        f"({algorithm.operations_per_address} * words * 2 * ports) / test_clock_mhz microseconds, rounded to 0.01"
        if verified
        else None
    )
    return MarchAlgorithmTiming(
        algorithm_id=algorithm.algorithm_id,
        name=algorithm.name,
        logical_operations_expression=f"{algorithm.operations_per_address}N{suffix}",
        logical_operations_per_address=algorithm.operations_per_address,
        reads_expression=f"{algorithm.reads_per_address}N{suffix}",
        writes_expression=f"{algorithm.writes_per_address}N{suffix}",
        reads_per_address=algorithm.reads_per_address,
        writes_per_address=algorithm.writes_per_address,
        per_background=algorithm.per_background,
        traversals=MarchTraversalCounts(
            ascending=algorithm.ascending,
            descending=algorithm.descending,
            either=algorithm.either,
            full=algorithm.full_traversals,
        ),
        timing_status="verified_for_this_project" if verified else "blocked",
        timing_status_label="VERIFIED FOR THIS PROJECT" if verified else "BLOCKED / NOT VERIFIED",
        cycle_equation=cycle_eq,
        execution_time_equation=time_eq,
        execution_time_available=verified,
    )


def _example_frame(memories: pd.DataFrame) -> pd.DataFrame:
    picked: list[pd.Series] = []
    seen: set[str] = set()
    for _, group in memories.groupby("mem_type", sort=True):
        ordered = group.sort_values(["words", "test_clock_mhz", "mem_id"])
        for row in (ordered.iloc[0], ordered.iloc[-1]):
            if row["mem_id"] not in seen:
                picked.append(row)
                seen.add(row["mem_id"])
    return pd.DataFrame(picked)


def _example_row(row: object) -> MarchMemoryTimingExample:
    words = int(getattr(row, "words"))
    ports = int(getattr(row, "ports"))
    clock = float(getattr(row, "test_clock_mhz"))
    return MarchMemoryTimingExample(
        mem_id=str(getattr(row, "mem_id")),
        mem_type=str(getattr(row, "mem_type")),
        words=words,
        width_bits=int(getattr(row, "width_bits")),
        ports=ports,
        test_clock_mhz=clock,
        algorithms=[evaluate_algorithm(item.algorithm_id, words, ports, clock) for item in _ALGORITHMS],
    )
