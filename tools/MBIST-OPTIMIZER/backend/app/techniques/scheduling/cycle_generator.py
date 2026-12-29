"""Phase 3 — Additive Cycle-Level MBIST Data Generator.

Expands existing March sequences (march_catalog.csv), verified cycle/timing
equations (timing.py), and memory power profiles (power_profiles.csv) into
deterministic cycle/operation records.

Does not invent read/write-specific power values or modify existing datasets,
APIs, scheduling engines, or Phase 2 evaluators.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Iterator
from pathlib import Path

from app.core.config import PROJECT_ROOT
from app.core.errors import DatasetLoadError, SchedulingError
from app.data.pmic_adapter import DEFAULT_PMIC_CATALOG_PATH, load_pmic_inventory
from app.schemas.pmic_cycle_power import (
    CycleDatasetSummary,
    CycleOperationRecord,
    MemoryCycleTraceSummary,
)
from app.techniques.march_selection.timing import (
    UNIFIED_BACKGROUNDS,
    march_c_minus_cycles,
    march_ss_cycles,
    mats_plus_cycles,
)
from app.techniques.scheduling.pmic_engine import SILICON_DISCLAIMER
from app.techniques.scheduling.time_power import load_pmic_power_profiles

DEFAULT_MARCH_CATALOG_PATH = (
    PROJECT_ROOT / "data" / "PMIC Dataset" / "generated" / "march_catalog.csv"
    if (PROJECT_ROOT / "data" / "PMIC Dataset" / "generated" / "march_catalog.csv").is_file()
    else Path("data/PMIC Dataset/generated/march_catalog.csv")
)

_ELEMENT_RE = re.compile(r"\{([^}]+)\}")
_TIMING_CYCLE_FN = {
    "MATS_PLUS": mats_plus_cycles,
    "MARCH_C_MINUS": march_c_minus_cycles,
    "MARCH_SS": march_ss_cycles,
}


def parse_march_sequence(sequence_str: str) -> list[list[str]]:
    """Parse a March sequence string like '{w0}; {r0, w1}' into element op lists."""
    elements = _ELEMENT_RE.findall(sequence_str)
    if not elements:
        raise DatasetLoadError(f"Could not parse March sequence: {sequence_str!r}")
    return [[op.strip() for op in elem.split(",") if op.strip()] for elem in elements]


def load_qualified_march_sequences(
    march_catalog_path: Path | None = None,
) -> dict[str, list[list[str]]]:
    """Load qualified March algorithm sequences from march_catalog.csv."""
    path = march_catalog_path or DEFAULT_MARCH_CATALOG_PATH
    if not path.is_file():
        raise DatasetLoadError(f"March catalog file not found: {path}")

    sequences: dict[str, list[list[str]]] = {}
    with path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            alg_id = row["algorithm_id"].strip()
            if alg_id not in _TIMING_CYCLE_FN:
                continue
            parsed = parse_march_sequence(row["algorithm_sequence"])
            expected_ops = int(row["ops_per_address"])
            actual_ops = sum(len(elem) for elem in parsed)
            if actual_ops != expected_ops:
                raise DatasetLoadError(
                    f"March sequence op count mismatch for {alg_id}: {actual_ops} != {expected_ops}"
                )
            sequences[alg_id] = parsed
    return sequences


def _load_test_ports_map(catalog_path: Path | None = None) -> dict[str, int]:
    path = catalog_path or DEFAULT_PMIC_CATALOG_PATH
    if not path.is_file():
        raise DatasetLoadError(f"PMIC memory catalog not found: {path}")
    ports_map: dict[str, int] = {}
    with path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            ports_map[row["memory_id"].strip()] = int(row["test_ports"])
    return ports_map


def iter_memory_cycle_records(
    memory_id: str,
    algorithm_id: str = "MARCH_SS",
) -> Iterator[CycleOperationRecord]:
    """Yield deterministic cycle/operation records for a single PMIC-7A memory."""
    if algorithm_id not in _TIMING_CYCLE_FN:
        raise SchedulingError(
            f"Unsupported or unqualified algorithm_id '{algorithm_id}'. "
            f"Supported: {sorted(_TIMING_CYCLE_FN)}"
        )

    inv = load_pmic_inventory()
    if memory_id not in inv.mem_id:
        raise SchedulingError(f"Unknown memory_id '{memory_id}'.")

    idx = inv.mem_id.index(memory_id)
    words = int(inv.numeric[idx, 1])  # words
    test_clock_mhz = float(inv.numeric[idx, 4])  # test_clock_mhz
    controller_id = inv.controller[idx]
    power_domain_id = inv.domain[idx]

    test_ports = _load_test_ports_map()[memory_id]
    profiles = load_pmic_power_profiles(inventory=inv)
    prof = profiles[memory_id]
    elements = load_qualified_march_sequences()[algorithm_id]

    cycle_dur_us = 1.0 / test_clock_mhz
    cycle_index = 0

    for port_idx in range(test_ports):
        for bg_idx in range(UNIFIED_BACKGROUNDS):
            for elem_idx, ops in enumerate(elements):
                for addr in range(words):
                    for op in ops:
                        yield CycleOperationRecord(
                            memory_id=memory_id,
                            controller_id=controller_id,
                            power_domain_id=power_domain_id,
                            march_algorithm=algorithm_id,
                            background_index=bg_idx,
                            port_index=port_idx,
                            march_element_index=elem_idx,
                            address=addr,
                            operation=op,
                            cycle_index=cycle_index,
                            timestamp_us=round(cycle_index * cycle_dur_us, 6),
                            cycle_duration_us=round(cycle_dur_us, 6),
                            active_power_mw=prof.active_power_mw,
                            leakage_power_mw=prof.leakage_power_mw,
                            voltage_nominal_v=prof.voltage_nominal_v,
                        )
                        cycle_index += 1


def generate_memory_cycle_records(
    memory_id: str,
    algorithm_id: str = "MARCH_SS",
) -> list[CycleOperationRecord]:
    """Return all cycle/operation records for a single PMIC-7A memory."""
    return list(iter_memory_cycle_records(memory_id=memory_id, algorithm_id=algorithm_id))


def summarize_cycle_dataset(
    algorithm_id: str = "MARCH_SS",
    memory_ids: list[str] | None = None,
) -> CycleDatasetSummary:
    """Compute cycle/operation summary across PMIC-7A memories without altering existing files."""
    if algorithm_id not in _TIMING_CYCLE_FN:
        raise SchedulingError(f"Unsupported algorithm_id '{algorithm_id}'.")

    inv = load_pmic_inventory()
    ports_map = _load_test_ports_map()
    profiles = load_pmic_power_profiles(inventory=inv)
    elements = load_qualified_march_sequences()[algorithm_id]
    cycle_fn = _TIMING_CYCLE_FN[algorithm_id]

    ops_per_addr = sum(len(elem) for elem in elements)
    reads_per_addr = sum(1 for elem in elements for op in elem if op.startswith("r"))
    writes_per_addr = sum(1 for elem in elements for op in elem if op.startswith("w"))

    target_ids = memory_ids if memory_ids is not None else list(inv.mem_id)
    summaries: list[MemoryCycleTraceSummary] = []
    total_cycles = 0
    total_duration_us = 0.0

    for mem_id in target_ids:
        if mem_id not in inv.mem_id:
            raise SchedulingError(f"Unknown memory_id '{mem_id}'.")
        idx = inv.mem_id.index(mem_id)
        words = int(inv.numeric[idx, 1])
        test_clock_mhz = float(inv.numeric[idx, 4])
        test_ports = ports_map[mem_id]
        prof = profiles[mem_id]

        cycles = cycle_fn(words, test_ports)
        dur_us = round(cycles / test_clock_mhz, 3)
        read_count = reads_per_addr * words * UNIFIED_BACKGROUNDS * test_ports
        write_count = writes_per_addr * words * UNIFIED_BACKGROUNDS * test_ports

        total_cycles += cycles
        total_duration_us += dur_us

        summaries.append(
            MemoryCycleTraceSummary(
                memory_id=mem_id,
                controller_id=inv.controller[idx],
                power_domain_id=inv.domain[idx],
                march_algorithm=algorithm_id,
                test_clock_mhz=test_clock_mhz,
                words=words,
                test_ports=test_ports,
                backgrounds=UNIFIED_BACKGROUNDS,
                ops_per_address=ops_per_addr,
                total_cycles=cycles,
                read_count=read_count,
                write_count=write_count,
                total_duration_us=dur_us,
                active_power_mw=prof.active_power_mw,
                leakage_power_mw=prof.leakage_power_mw,
                voltage_nominal_v=prof.voltage_nominal_v,
                silicon_disclaimer=SILICON_DISCLAIMER,
            )
        )

    return CycleDatasetSummary(
        march_algorithm=algorithm_id,
        memory_count=len(summaries),
        total_cycles=total_cycles,
        total_duration_us=round(total_duration_us, 3),
        memory_summaries=summaries,
        silicon_disclaimer=SILICON_DISCLAIMER,
    )


def export_cycle_records_csv(
    output_path: Path,
    memory_ids: list[str] | None = None,
    algorithm_id: str = "MARCH_SS",
) -> int:
    """Stream deterministic cycle/operation records to a separate CSV file."""
    inv = load_pmic_inventory()
    target_ids = memory_ids if memory_ids is not None else list(inv.mem_id)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = list(CycleOperationRecord.model_fields.keys())
    written = 0
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for mem_id in target_ids:
            for rec in iter_memory_cycle_records(memory_id=mem_id, algorithm_id=algorithm_id):
                writer.writerow(rec.model_dump())
                written += 1
    return written
