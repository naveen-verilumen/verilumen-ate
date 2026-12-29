"""Unit tests for FaultRiskDataLoader in Technique 2 Stage 7B Phase 2."""

from pathlib import Path
import pandas as pd
import pytest

from app.core.config import settings
from app.techniques.fault_risk.data_loader import (
    EXPECTED_PROCESS_A_EVENTS,
    EXPECTED_PROCESS_B_EVENTS,
    EXPECTED_ROM_MEMORIES,
    EXPECTED_SRAM_MEMORIES,
    EXPECTED_TOTAL_DIES,
    EXPECTED_TOTAL_EVENTS,
    EXPECTED_TOTAL_MEMORIES,
    FaultRiskDataLoader,
)
from app.techniques.fault_risk.schemas import FaultRiskValidationError


def test_successful_load():
    """Verify loading real synthetic datasets passes all domain validations."""
    loader = FaultRiskDataLoader(settings.data_dir)
    bundle = loader.load_data()

    assert len(bundle.dies) == EXPECTED_TOTAL_DIES
    assert len(bundle.memories) == EXPECTED_TOTAL_MEMORIES
    assert len(bundle.sram_memories) == EXPECTED_SRAM_MEMORIES
    assert len(bundle.memories[bundle.memories["mem_type"] == "ROM"]) == EXPECTED_ROM_MEMORIES
    assert len(bundle.events) == EXPECTED_TOTAL_EVENTS

    # Verify Process A and B separation
    assert len(bundle.process_a_events) == EXPECTED_PROCESS_A_EVENTS
    assert len(bundle.process_b_events) == EXPECTED_PROCESS_B_EVENTS

    # Verify Process A fault breakdown matches frozen Phase 1.7 contract
    a_counts = bundle.process_a_events["fault_type"].value_counts().to_dict()
    assert a_counts == {
        "SAF": 3651,
        "TF": 1975,
        "CFid": 1229,
        "RDF": 998,
        "CFin": 888,
        "ADF": 675,
        "DRDF": 559,
        "WDF": 297,
    }

    # Verify Process B fault breakdown
    b_counts = bundle.process_b_events["fault_type"].value_counts().to_dict()
    assert b_counts == {
        "DRDF": 132,
        "RDF": 63,
    }

    # Dynamic affected dies (Amendment 1)
    affected_dies_count = len(bundle.dies[bundle.dies["march_failing_mems"] > 0])
    assert affected_dies_count == 8566
    assert bundle.process_a_events["die_id"].nunique() == affected_dies_count


def test_missing_file_raises_validation_error(tmp_path: Path):
    """Verify that a missing CSV raises FaultRiskValidationError."""
    loader = FaultRiskDataLoader(tmp_path)
    with pytest.raises(FaultRiskValidationError, match="Required dataset file is missing"):
        loader.load_data()


def test_missing_columns_raises_validation_error(tmp_path: Path):
    """Verify that missing required columns raise FaultRiskValidationError."""
    # Write invalid memories.csv missing total_bits
    pd.DataFrame({"mem_id": ["MEM0001"], "mem_type": ["SRAM_SP"]}).to_csv(
        tmp_path / "memories.csv", index=False
    )
    pd.DataFrame({"die_id": ["D0001"]}).to_csv(tmp_path / "die_results.csv", index=False)
    pd.DataFrame({"die_id": ["D0001"]}).to_csv(tmp_path / "fail_events.csv", index=False)

    loader = FaultRiskDataLoader(tmp_path)
    with pytest.raises(FaultRiskValidationError, match="missing required columns"):
        loader.load_data()


def test_rom_fail_event_raises_validation_error(tmp_path: Path):
    """Verify fail-closed error if any fail event references a ROM memory."""
    # Copy valid files to tmp_path and corrupt fail_events with a ROM memory
    mems = pd.read_csv(settings.data_dir / "memories.csv")
    dies = pd.read_csv(settings.data_dir / "die_results.csv")
    events = pd.read_csv(settings.data_dir / "fail_events.csv")

    rom_id = mems[mems["mem_type"] == "ROM"]["mem_id"].iloc[0]
    corrupted_events = events.copy()
    corrupted_events.loc[0, "mem_id"] = rom_id

    mems.to_csv(tmp_path / "memories.csv", index=False)
    dies.to_csv(tmp_path / "die_results.csv", index=False)
    corrupted_events.to_csv(tmp_path / "fail_events.csv", index=False)

    loader = FaultRiskDataLoader(tmp_path)
    with pytest.raises(FaultRiskValidationError, match="Fail events detected on excluded ROM memories"):
        loader.load_data()


def test_event_count_mismatch_raises_validation_error(tmp_path: Path):
    """Verify fail-closed error if die event tallies mismatch total fail events."""
    mems = pd.read_csv(settings.data_dir / "memories.csv")
    dies = pd.read_csv(settings.data_dir / "die_results.csv")
    events = pd.read_csv(settings.data_dir / "fail_events.csv")

    corrupted_dies = dies.copy()
    # Modify march_failing_mems on first die
    corrupted_dies.loc[0, "march_failing_mems"] += 1

    mems.to_csv(tmp_path / "memories.csv", index=False)
    corrupted_dies.to_csv(tmp_path / "die_results.csv", index=False)
    events.to_csv(tmp_path / "fail_events.csv", index=False)

    loader = FaultRiskDataLoader(tmp_path)
    with pytest.raises(FaultRiskValidationError, match="Expected 10272 March failing memory events"):
        loader.load_data()


def test_process_a_b_isolation():
    """Verify Process A and Process B dataframes are strictly segregated."""
    loader = FaultRiskDataLoader(settings.data_dir)
    bundle = loader.load_data()

    assert (bundle.process_a_events["event_source"] == "standard").all()
    assert (bundle.process_b_events["event_source"] == "retention_bake").all()
    assert len(bundle.process_a_events) + len(bundle.process_b_events) == len(bundle.events)


def test_shuffled_events_raises_validation_error(tmp_path: Path):
    """Verify fail-closed rejection if event rows are shuffled (positional reconstruction fails)."""
    mems = pd.read_csv(settings.data_dir / "memories.csv")
    dies = pd.read_csv(settings.data_dir / "die_results.csv")
    events = pd.read_csv(settings.data_dir / "fail_events.csv")

    shuffled_events = events.sample(frac=1.0, random_state=42).reset_index(drop=True)

    mems.to_csv(tmp_path / "memories.csv", index=False)
    dies.to_csv(tmp_path / "die_results.csv", index=False)
    shuffled_events.to_csv(tmp_path / "fail_events.csv", index=False)

    loader = FaultRiskDataLoader(tmp_path)
    with pytest.raises(FaultRiskValidationError, match="Event rows are not contiguously grouped|Die ordering mismatch"):
        loader.load_data()


def test_shuffled_dies_raises_validation_error(tmp_path: Path):
    """Verify fail-closed rejection if die rows are shuffled (die ordering mismatch)."""
    mems = pd.read_csv(settings.data_dir / "memories.csv")
    dies = pd.read_csv(settings.data_dir / "die_results.csv")
    events = pd.read_csv(settings.data_dir / "fail_events.csv")

    shuffled_dies = dies.sample(frac=1.0, random_state=42).reset_index(drop=True)

    mems.to_csv(tmp_path / "memories.csv", index=False)
    shuffled_dies.to_csv(tmp_path / "die_results.csv", index=False)
    events.to_csv(tmp_path / "fail_events.csv", index=False)

    loader = FaultRiskDataLoader(tmp_path)
    with pytest.raises(FaultRiskValidationError, match="Die ordering mismatch between die_results and fail_events"):
        loader.load_data()


def test_event_source_column_precedence(tmp_path: Path):
    """Verify that when event_source is present, classification succeeds even with shuffled rows."""
    mems = pd.read_csv(settings.data_dir / "memories.csv")
    dies = pd.read_csv(settings.data_dir / "die_results.csv")
    events = pd.read_csv(settings.data_dir / "fail_events.csv")

    # Add explicit source tags
    loader_canonical = FaultRiskDataLoader(settings.data_dir)
    bundle_canonical = loader_canonical.load_data()
    labeled_events = pd.concat([
        bundle_canonical.process_a_events,
        bundle_canonical.process_b_events,
    ]).sample(frac=1.0, random_state=99).reset_index(drop=True)

    # Shuffled dies as well
    shuffled_dies = dies.sample(frac=1.0, random_state=77).reset_index(drop=True)

    mems.to_csv(tmp_path / "memories.csv", index=False)
    shuffled_dies.to_csv(tmp_path / "die_results.csv", index=False)
    labeled_events.to_csv(tmp_path / "fail_events.csv", index=False)

    loader = FaultRiskDataLoader(tmp_path)
    bundle = loader.load_data()

    assert len(bundle.process_a_events) == EXPECTED_PROCESS_A_EVENTS
    assert len(bundle.process_b_events) == EXPECTED_PROCESS_B_EVENTS
    assert (bundle.process_a_events["event_source"] == "standard").all()
    assert (bundle.process_b_events["event_source"] == "retention_bake").all()
