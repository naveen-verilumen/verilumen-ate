"""Independent validation and regression tests for Phase 3 Cycle-Level MBIST Data Generator."""

from __future__ import annotations

import hashlib

import pytest

from app.core.errors import SchedulingError
from app.data.pmic_adapter import load_pmic_dataframe, load_pmic_inventory
from app.techniques.march_selection.timing import (
    evaluate_algorithm,
    march_ss_cycles,
    march_ss_time_us,
)
from app.techniques.scheduling.cycle_generator import (
    export_cycle_records_csv,
    generate_memory_cycle_records,
    load_qualified_march_sequences,
    summarize_cycle_dataset,
)
from app.techniques.scheduling.pmic_engine import SILICON_DISCLAIMER
from app.techniques.scheduling.time_power import load_pmic_power_profiles


def test_march_sequences_match_timing_module():
    seqs = load_qualified_march_sequences()
    assert set(seqs.keys()) == {"MATS_PLUS", "MARCH_C_MINUS", "MARCH_SS"}

    mapping = {
        "MATS_PLUS": "MATS+",
        "MARCH_C_MINUS": "MarchC-",
        "MARCH_SS": "MarchSS",
    }
    for csv_id, timing_id in mapping.items():
        ops = [op for elem in seqs[csv_id] for op in elem]
        reads = sum(1 for op in ops if op.startswith("r"))
        writes = sum(1 for op in ops if op.startswith("w"))
        ev = evaluate_algorithm(timing_id, words=1, ports=1, test_clock_mhz=25.0)
        assert len(ops) == ev.logical_operations
        assert reads == ev.reads
        assert writes == ev.writes


def test_cycle_dataset_summary_matches_catalog_and_timing():
    df = load_pmic_dataframe()
    summary = summarize_cycle_dataset(algorithm_id="MARCH_SS")

    assert summary.is_synthetic is True
    assert summary.silicon_disclaimer == SILICON_DISCLAIMER
    assert summary.memory_count == 24
    assert summary.total_cycles == 1_126_400
    assert summary.total_duration_us == pytest.approx(46858.24, abs=1e-3)

    by_id = {m.memory_id: m for m in summary.memory_summaries}
    for _, row in df.iterrows():
        mem_id = row["mem_id"]
        m_sum = by_id[mem_id]
        words = int(row["words"])
        ports = int(row["ports"])
        # Note: RF_2P (MEM_TRIM_RF*) has ports=2 functional ports but test_ports=1
        test_ports = 1 if mem_id.startswith("MEM_TRIM_RF") else ports
        clock = float(row["test_clock_mhz"])

        assert m_sum.total_cycles == march_ss_cycles(words, test_ports)
        assert m_sum.total_duration_us == pytest.approx(march_ss_time_us(words, test_ports, clock), abs=1e-3)
        assert m_sum.total_duration_us == pytest.approx(float(row["march_ss_time_us"]), abs=1e-3)
        assert m_sum.read_count + m_sum.write_count == m_sum.total_cycles


@pytest.mark.parametrize("mem_id", ["MEM_TRIM_RF0", "MEM_ADC_FIFO0"])
def test_cycle_records_timing_operations_and_no_invented_power(mem_id: str):
    inv = load_pmic_inventory()
    profiles = load_pmic_power_profiles(inventory=inv)
    prof = profiles[mem_id]
    idx = inv.mem_id.index(mem_id)
    expected_dur_us = float(inv.duration_us[idx])
    expected_clock_mhz = float(inv.numeric[idx, 4])

    records = generate_memory_cycle_records(mem_id, algorithm_id="MARCH_SS")
    assert len(records) > 0

    # Verify cycle_index monotonicity, timestamps, and zero invented read/write power
    for expected_idx, rec in enumerate(records):
        assert rec.memory_id == mem_id
        assert rec.controller_id == inv.controller[idx]
        assert rec.march_algorithm == "MARCH_SS"
        assert rec.operation in ("r0", "r1", "w0", "w1")
        assert rec.cycle_index == expected_idx
        assert rec.timestamp_us == pytest.approx(expected_idx / expected_clock_mhz, abs=1e-6)
        assert rec.active_power_mw == prof.active_power_mw
        assert rec.leakage_power_mw == prof.leakage_power_mw
        assert rec.voltage_nominal_v == prof.voltage_nominal_v
        assert rec.is_synthetic is True
        assert "SYNTHETIC" in rec.provenance

    last = records[-1]
    assert last.timestamp_us + last.cycle_duration_us == pytest.approx(expected_dur_us, abs=1e-3)


def test_cycle_csv_export_reproducibility(tmp_path):
    p1 = tmp_path / "run1.csv"
    p2 = tmp_path / "run2.csv"

    n1 = export_cycle_records_csv(p1, memory_ids=["MEM_TRIM_RF0"], algorithm_id="MATS_PLUS")
    n2 = export_cycle_records_csv(p2, memory_ids=["MEM_TRIM_RF0"], algorithm_id="MATS_PLUS")

    # MATS+ on MEM_TRIM_RF0 (256 words, 2 backgrounds, 1 test port, 5 ops) = 2560 cycles
    assert n1 == n2 == 2560
    h1 = hashlib.sha256(p1.read_bytes()).hexdigest()
    h2 = hashlib.sha256(p2.read_bytes()).hexdigest()
    assert h1 == h2


def test_unsupported_algorithm_or_memory_raises():
    with pytest.raises(SchedulingError):
        generate_memory_cycle_records("MEM_TRIM_RF0", algorithm_id="MARCH_LR")
    with pytest.raises(SchedulingError):
        generate_memory_cycle_records("NON_EXISTENT_MEM", algorithm_id="MARCH_SS")
