"""Automated tests for M5 IG-XL Log Parser."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ate_simulator import AteSimulatorConfig, SyntheticAteSimulator
from defect_generator import DefectGeneratorConfig, SyntheticDefectGenerator
from igxl_log_generator import SyntheticIgxlLogRenderer
from igxl_parser import (
    IgxlLogParser,
    LogParseError,
    validate_parsed_against_execution,
)


def test_parse_both_modes_and_validate(tmp_path: Path) -> None:
    gt_cfg = DefectGeneratorConfig(seed=42, pass_dies=2, fail_dies=3)
    SyntheticDefectGenerator(gt_cfg).generate_all(output_root=tmp_path)
    gt_path = tmp_path / gt_cfg.ground_truth_filename

    for mode in ("CHARACTERIZATION", "PRODUCTION"):
        exec_path = tmp_path / f"exec_{mode}.json"
        SyntheticAteSimulator(AteSimulatorConfig(seed=42, execution_mode=mode)).simulate_from_ground_truth(
            gt_path, exec_path
        )
        log_dir = tmp_path / f"logs_{mode}"
        SyntheticIgxlLogRenderer().render_from_execution_results(exec_path, log_dir)

        parsed = IgxlLogParser().parse_directory(log_dir)
        assert len(parsed) == 5
        res = validate_parsed_against_execution(parsed, exec_path)
        assert res.passed, f"Mismatches in {mode}: {res.mismatches}"


def test_malformed_log_raises_parse_error(tmp_path: Path) -> None:
    bad_log = tmp_path / "DIE_BAD.log"
    bad_log.write_text("Not a datalog\n", encoding="utf-8")

    with pytest.raises(LogParseError):
        IgxlLogParser().parse_file(bad_log)
