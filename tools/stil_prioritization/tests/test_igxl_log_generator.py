"""Automated tests for M4 Synthetic IG-XL Datalog Generator."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ate_simulator import AteSimulatorConfig, SyntheticAteSimulator
from defect_generator import DefectGeneratorConfig, SyntheticDefectGenerator
from igxl_log_generator import SyntheticIgxlLogRenderer, validate_log_directory


def test_igxl_log_rendering_and_validation(tmp_path: Path) -> None:
    gt_cfg = DefectGeneratorConfig(seed=42, pass_dies=2, fail_dies=3)
    SyntheticDefectGenerator(gt_cfg).generate_all(output_root=tmp_path)
    gt_path = tmp_path / gt_cfg.ground_truth_filename

    prod_exec = tmp_path / "prod_exec.json"
    SyntheticAteSimulator(AteSimulatorConfig(seed=42, execution_mode="PRODUCTION")).simulate_from_ground_truth(
        gt_path, prod_exec
    )

    log_dir = tmp_path / "logs_prod"
    written = SyntheticIgxlLogRenderer().render_from_execution_results(prod_exec, log_dir)
    assert len(written) == 5

    res = validate_log_directory(log_dir, prod_exec)
    assert res.passed, f"Log validation errors: {res.errors}"


def test_igxl_log_reproducibility(tmp_path: Path) -> None:
    gt_cfg = DefectGeneratorConfig(seed=42, pass_dies=1, fail_dies=2)
    SyntheticDefectGenerator(gt_cfg).generate_all(output_root=tmp_path)
    gt_path = tmp_path / gt_cfg.ground_truth_filename

    exec_path = tmp_path / "exec.json"
    SyntheticAteSimulator(AteSimulatorConfig(seed=42, execution_mode="PRODUCTION")).simulate_from_ground_truth(
        gt_path, exec_path
    )

    dir_a = tmp_path / "logs_a"
    dir_b = tmp_path / "logs_b"
    SyntheticIgxlLogRenderer().render_from_execution_results(exec_path, dir_a)
    SyntheticIgxlLogRenderer().render_from_execution_results(exec_path, dir_b)

    for idx in range(1, 4):
        name = f"DIE_{idx:03d}.log"
        assert (dir_a / name).read_text(encoding="utf-8") == (dir_b / name).read_text(encoding="utf-8")
