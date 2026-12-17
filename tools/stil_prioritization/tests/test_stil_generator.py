"""Automated tests for M1 Synthetic STIL Pattern Generator."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from stil_generator import (
    StilGeneratorConfig,
    SyntheticStilGenerator,
    validate_die_stil_directory,
)


def test_counts_uniqueness_and_distribution(tmp_path: Path) -> None:
    cfg = StilGeneratorConfig(seed=42)
    gen = SyntheticStilGenerator(cfg)
    files = gen.generate_die("DIE_TEST", output_root=tmp_path)

    assert len(files) == 10
    assert sum(len(f.patterns) for f in files) == 2000

    result = validate_die_stil_directory(tmp_path / "DIE_TEST", cfg)
    assert result.passed, f"Validation errors: {result.errors}"
    assert result.file_count == 10
    assert result.total_patterns == 2000
    assert result.unique_patterns == 2000


def test_reproducibility_with_seed_42(tmp_path: Path) -> None:
    cfg = StilGeneratorConfig(seed=42)
    gen_a = SyntheticStilGenerator(cfg)
    gen_b = SyntheticStilGenerator(cfg)

    dir_a = tmp_path / "run_a"
    dir_b = tmp_path / "run_b"
    gen_a.generate_die("DIE_001", output_root=dir_a)
    gen_b.generate_die("DIE_001", output_root=dir_b)

    for idx in range(1, 11):
        name = f"STIL_{idx:03d}.stil"
        assert (dir_a / "DIE_001" / name).read_text(encoding="utf-8") == (
            dir_b / "DIE_001" / name
        ).read_text(encoding="utf-8")
