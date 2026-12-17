"""Automated tests for M2 Synthetic Die and Defect Generator."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from defect_generator import (
    DefectGeneratorConfig,
    SyntheticDefectGenerator,
    validate_defect_ground_truth,
)


def test_die_counts_and_defect_consistency(tmp_path: Path) -> None:
    cfg = DefectGeneratorConfig(seed=42, pass_dies=20, fail_dies=30)
    gen = SyntheticDefectGenerator(cfg)
    profiles = gen.generate_all(output_root=tmp_path)

    assert len(profiles) == 50
    result = validate_defect_ground_truth(tmp_path / cfg.ground_truth_filename, cfg)
    assert result.passed, f"Validation errors: {result.errors}"
    assert result.pass_dies == 20
    assert result.fail_dies == 30


def test_defect_reproducibility_seed_42(tmp_path: Path) -> None:
    cfg = DefectGeneratorConfig(seed=42)
    gen_a = SyntheticDefectGenerator(cfg)
    gen_b = SyntheticDefectGenerator(cfg)

    dir_a = tmp_path / "run_a"
    dir_b = tmp_path / "run_b"
    gen_a.generate_all(output_root=dir_a)
    gen_b.generate_all(output_root=dir_b)

    assert (dir_a / cfg.ground_truth_filename).read_text(encoding="utf-8") == (
        dir_b / cfg.ground_truth_filename
    ).read_text(encoding="utf-8")


def test_failures_distributed_across_all_10_stil_files(tmp_path: Path) -> None:
    cfg = DefectGeneratorConfig(seed=42, pass_dies=20, fail_dies=30, affected_stil_count_range=(2, 5))
    profiles = SyntheticDefectGenerator(cfg).generate_all(output_root=tmp_path)

    stil_files_with_failures = {
        ap.stil_file
        for p in profiles
        if p.expected_result == "FAIL"
        for ap in p.affected_patterns
    }
    assert len(stil_files_with_failures) == 10

