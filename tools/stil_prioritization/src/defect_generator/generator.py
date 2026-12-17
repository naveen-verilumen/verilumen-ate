"""Deterministic synthetic die and defect profile generator (M2)."""

import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List

from stil_generator.config import StilGeneratorConfig
from stil_generator.generator import GeneratedPattern

from .config import DefectGeneratorConfig, DefectTypeSpec


@dataclass(frozen=True)
class AffectedPattern:
    """Maps a die defect to an affected pattern in a specific STIL file."""

    pattern_id: str
    global_index: int
    stil_file: str
    pattern_type: str
    target_pins: tuple[str, ...]


@dataclass(frozen=True)
class DieDefectProfile:
    """Ground-truth defect profile for a single die."""

    die_id: str
    site: int
    x: int
    y: int
    expected_result: str  # "PASS" | "FAIL"
    defect_types: tuple[str, ...]
    affected_patterns: tuple[AffectedPattern, ...]


class SyntheticDefectGenerator:
    """Generates die defect profiles and maps them to STIL patterns."""

    def __init__(
        self,
        config: DefectGeneratorConfig | None = None,
        stil_config: StilGeneratorConfig | None = None,
    ) -> None:
        self.config = config or DefectGeneratorConfig()
        self.config.validate()
        self.stil_config = stil_config or StilGeneratorConfig(seed=self.config.seed)
        self.stil_config.validate()

    def _build_die_pattern_index(self, die_id: str) -> List[tuple[str, GeneratedPattern]]:
        """Deterministically reconstruct the 2,000 pattern metadata entries for a die."""
        rng = random.Random(f"{self.stil_config.seed}:{die_id}")
        per_type = self.stil_config.patterns_per_file // len(self.stil_config.pattern_types)
        entries: List[tuple[str, GeneratedPattern]] = []

        for file_idx in range(self.stil_config.files_per_die):
            stil_file = f"STIL_{file_idx + 1:03d}.stil"
            schedule = []
            for ptype in self.stil_config.pattern_types:
                schedule.extend([ptype] * per_type)
            rng.shuffle(schedule)

            for local_idx in range(self.stil_config.patterns_per_file):
                global_idx = file_idx * self.stil_config.patterns_per_file + local_idx
                ptype = schedule[local_idx]
                vec_count = rng.randint(*ptype.vector_range)
                cpv = rng.uniform(*ptype.cycle_per_vector_range)
                cyc_count = max(vec_count, int(round(vec_count * cpv)))
                pat = GeneratedPattern(
                    pattern_id=f"{ptype.prefix}_{global_idx:04d}",
                    global_index=global_idx,
                    file_index=file_idx,
                    local_index=local_idx,
                    pattern_type=ptype.name,
                    vector_count=vec_count,
                    cycle_count=cyc_count,
                    target_pins=ptype.target_pins,
                )
                entries.append((stil_file, pat))
        return entries

    def _select_defect_type(self, rng: random.Random) -> DefectTypeSpec:
        specs = list(self.config.defect_specs.values())
        weights = [s.weight for s in specs]
        return rng.choices(specs, weights=weights, k=1)[0]

    def generate_all(self, output_root: Path | None = None) -> List[DieDefectProfile]:
        """Generate all die profiles and write separate defect ground truth."""
        rng = random.Random(self.config.seed)
        labels = ["PASS"] * self.config.pass_dies + ["FAIL"] * self.config.fail_dies
        rng.shuffle(labels)

        profiles: List[DieDefectProfile] = []
        for idx, label in enumerate(labels):
            die_id = f"DIE_{idx + 1:03d}"
            x = 10 + (idx % 10)
            y = -10 - (idx // 10)

            if label == "PASS":
                profiles.append(
                    DieDefectProfile(
                        die_id=die_id,
                        site=0,
                        x=x,
                        y=y,
                        expected_result="PASS",
                        defect_types=(),
                        affected_patterns=(),
                    )
                )
                continue

            defect_spec = self._select_defect_type(rng)
            pattern_index = self._build_die_pattern_index(die_id)
            all_stil_files = [f"STIL_{i + 1:03d}.stil" for i in range(self.stil_config.files_per_die)]
            k_files = rng.randint(*self.config.affected_stil_count_range)
            selected_files = set(rng.sample(all_stil_files, k=min(k_files, len(all_stil_files))))
            affected: List[AffectedPattern] = []

            for stil_file, pat in pattern_index:
                if stil_file not in selected_files:
                    continue
                if pat.pattern_type in defect_spec.sensitive_pattern_types:
                    if rng.random() < defect_spec.detection_probability:
                        affected.append(
                            AffectedPattern(
                                pattern_id=pat.pattern_id,
                                global_index=pat.global_index,
                                stil_file=stil_file,
                                pattern_type=pat.pattern_type,
                                target_pins=defect_spec.target_pins,
                            )
                        )

            # Guarantee at least one affected pattern for a FAIL die
            if not affected:
                candidates = [
                    (sf, p)
                    for sf, p in pattern_index
                    if sf in selected_files and p.pattern_type in defect_spec.sensitive_pattern_types
                ]
                sf, p = rng.choice(candidates)
                affected.append(
                    AffectedPattern(
                        pattern_id=p.pattern_id,
                        global_index=p.global_index,
                        stil_file=sf,
                        pattern_type=p.pattern_type,
                        target_pins=defect_spec.target_pins,
                    )
                )

            profiles.append(
                DieDefectProfile(
                    die_id=die_id,
                    site=0,
                    x=x,
                    y=y,
                    expected_result="FAIL",
                    defect_types=(defect_spec.name,),
                    affected_patterns=tuple(affected),
                )
            )

        root = output_root or Path(self.config.dataset_root)
        root.mkdir(parents=True, exist_ok=True)
        gt_path = root / self.config.ground_truth_filename
        payload = {
            "seed": self.config.seed,
            "total_dies": self.config.total_dies,
            "pass_dies": self.config.pass_dies,
            "fail_dies": self.config.fail_dies,
            "dies": [asdict(p) for p in profiles],
        }
        gt_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return profiles
