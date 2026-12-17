"""Automated tests for M3 Synthetic ATE Execution Simulator."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ate_simulator import (
    AteSimulatorConfig,
    SyntheticAteSimulator,
    validate_execution_results,
)
from defect_generator import DefectGeneratorConfig, SyntheticDefectGenerator


def test_characterization_and_production_modes(tmp_path: Path) -> None:
    gt_cfg = DefectGeneratorConfig(seed=42, pass_dies=2, fail_dies=3)
    SyntheticDefectGenerator(gt_cfg).generate_all(output_root=tmp_path)
    gt_path = tmp_path / gt_cfg.ground_truth_filename

    char_out = tmp_path / "char.json"
    char_sim = SyntheticAteSimulator(AteSimulatorConfig(seed=42, execution_mode="CHARACTERIZATION"))
    char_res = char_sim.simulate_from_ground_truth(gt_path, char_out)
    assert len(char_res) == 5
    assert validate_execution_results(char_out, expected_dies=5).passed

    prod_out = tmp_path / "prod.json"
    prod_sim = SyntheticAteSimulator(AteSimulatorConfig(seed=42, execution_mode="PRODUCTION"))
    prod_res = prod_sim.simulate_from_ground_truth(gt_path, prod_out)
    assert len(prod_res) == 5
    assert validate_execution_results(prod_out, expected_dies=5).passed

    for c_die, p_die in zip(char_res, prod_res):
        assert c_die.overall_result == p_die.overall_result
        assert c_die.first_failing_pattern == p_die.first_failing_pattern
        if p_die.overall_result == "FAIL":
            assert p_die.executed_patterns < 2000
            assert any(p.execution_result == "UNKNOWN" for p in p_die.patterns)
        else:
            assert p_die.executed_patterns == 2000
            assert all(p.execution_result == "PASS" for p in p_die.patterns)


def test_ate_reproducibility_seed_42(tmp_path: Path) -> None:
    gt_cfg = DefectGeneratorConfig(seed=42, pass_dies=2, fail_dies=3)
    SyntheticDefectGenerator(gt_cfg).generate_all(output_root=tmp_path)
    gt_path = tmp_path / gt_cfg.ground_truth_filename

    out_a = tmp_path / "prod_a.json"
    out_b = tmp_path / "prod_b.json"
    SyntheticAteSimulator(AteSimulatorConfig(seed=42, execution_mode="PRODUCTION")).simulate_from_ground_truth(
        gt_path, out_a
    )
    SyntheticAteSimulator(AteSimulatorConfig(seed=42, execution_mode="PRODUCTION")).simulate_from_ground_truth(
        gt_path, out_b
    )
    assert out_a.read_text(encoding="utf-8") == out_b.read_text(encoding="utf-8")


def test_later_stil_files_observable_in_production(tmp_path: Path) -> None:
    gt_cfg = DefectGeneratorConfig(seed=42, pass_dies=20, fail_dies=30)
    SyntheticDefectGenerator(gt_cfg).generate_all(output_root=tmp_path)
    gt_path = tmp_path / gt_cfg.ground_truth_filename

    prod_out = tmp_path / "prod.json"
    prod_res = SyntheticAteSimulator(
        AteSimulatorConfig(seed=42, execution_mode="PRODUCTION")
    ).simulate_from_ground_truth(gt_path, prod_out)

    later_files = {f"STIL_{i:03d}.stil" for i in range(6, 11)}
    observed_fail_files = {
        p.stil_file
        for d in prod_res
        for p in d.patterns
        if p.execution_result == "FAIL"
    }
    assert observed_fail_files & later_files, "Expected at least one failure in STIL_006..STIL_010 in Production"
