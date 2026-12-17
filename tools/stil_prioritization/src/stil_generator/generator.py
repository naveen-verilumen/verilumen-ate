"""Deterministic synthetic STIL pattern generator."""

import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List

from .config import PatternTypeSpec, StilGeneratorConfig


@dataclass(frozen=True)
class GeneratedPattern:
    """Metadata for a single synthetic pattern."""

    pattern_id: str
    global_index: int
    file_index: int
    local_index: int
    pattern_type: str
    vector_count: int
    cycle_count: int
    target_pins: tuple[str, ...]


@dataclass(frozen=True)
class GeneratedStilFile:
    """Metadata for a generated synthetic STIL file."""

    file_id: str
    file_path: Path
    patterns: tuple[GeneratedPattern, ...]


class SyntheticStilGenerator:
    """Generates 10 synthetic STIL files x 200 unique patterns per die."""

    def __init__(self, config: StilGeneratorConfig | None = None) -> None:
        self.config = config or StilGeneratorConfig()
        self.config.validate()

    def _build_balanced_type_schedule(self, rng: random.Random) -> List[PatternTypeSpec]:
        """Build a balanced schedule of pattern types for one STIL file."""
        per_type = self.config.patterns_per_file // len(self.config.pattern_types)
        schedule: List[PatternTypeSpec] = []
        for ptype in self.config.pattern_types:
            schedule.extend([ptype] * per_type)
        rng.shuffle(schedule)
        return schedule

    def _render_stil_file(
        self,
        die_id: str,
        file_id: str,
        patterns: List[GeneratedPattern],
    ) -> str:
        """Render a synthetic STIL file. Explicitly marked synthetic."""
        lines = [
            "STIL 1.0;",
            f"// SYNTHETIC STIL FILE - NOT TESTER-COMPATIBLE",
            f"// Die: {die_id} | File: {file_id} | Patterns: {len(patterns)}",
            "",
            "Signals {",
        ]
        for pin in self.config.observed_pins:
            direction = "Out" if pin.startswith("SCAN_OUT") else "In"
            lines.append(f"    {pin} {direction};")
        lines.extend(["}", ""])

        lines.append(f'PatternBurst "{file_id}_burst" {{')
        lines.append("    PatList {")
        for pat in patterns:
            lines.append(f'        "{pat.pattern_id}";')
        lines.extend(["    }", "}", ""])

        for pat in patterns:
            lines.extend(
                [
                    f'Pattern "{pat.pattern_id}" {{',
                    f"    // synthetic_type={pat.pattern_type} "
                    f"global_index={pat.global_index} "
                    f"vector_count={pat.vector_count} "
                    f"cycle_count={pat.cycle_count}",
                    f'    Ann {{* synthetic_pins={",".join(pat.target_pins)} *}}',
                    "    V { /* synthetic vector body */ }",
                    "}",
                    "",
                ]
            )
        return "\n".join(lines)

    def generate_die(self, die_id: str, output_root: Path | None = None) -> List[GeneratedStilFile]:
        """Generate 10 STIL files with 200 unique patterns each for a single die."""
        root = output_root or Path(self.config.dataset_root)
        die_dir = root / die_id
        die_dir.mkdir(parents=True, exist_ok=True)

        # Deterministic per-die RNG derived from base seed and die_id
        rng = random.Random(f"{self.config.seed}:{die_id}")
        generated_files: List[GeneratedStilFile] = []

        for file_idx in range(self.config.files_per_die):
            file_id = f"STIL_{file_idx + 1:03d}"
            file_path = die_dir / f"{file_id}.stil"
            type_schedule = self._build_balanced_type_schedule(rng)
            file_patterns: List[GeneratedPattern] = []

            for local_idx in range(self.config.patterns_per_file):
                global_idx = file_idx * self.config.patterns_per_file + local_idx
                ptype = type_schedule[local_idx]
                vec_count = rng.randint(*ptype.vector_range)
                cpv = rng.uniform(*ptype.cycle_per_vector_range)
                cyc_count = max(vec_count, int(round(vec_count * cpv)))

                pattern_id = f"{ptype.prefix}_{global_idx:04d}"
                file_patterns.append(
                    GeneratedPattern(
                        pattern_id=pattern_id,
                        global_index=global_idx,
                        file_index=file_idx,
                        local_index=local_idx,
                        pattern_type=ptype.name,
                        vector_count=vec_count,
                        cycle_count=cyc_count,
                        target_pins=ptype.target_pins,
                    )
                )

            content = self._render_stil_file(die_id, file_id, file_patterns)
            file_path.write_text(content, encoding="utf-8")
            generated_files.append(
                GeneratedStilFile(
                    file_id=file_id,
                    file_path=file_path,
                    patterns=tuple(file_patterns),
                )
            )

        manifest_path = die_dir / "stil_manifest.json"
        manifest = {
            "die_id": die_id,
            "seed": self.config.seed,
            "synthetic_only": True,
            "tester_compatible": False,
            "files_per_die": self.config.files_per_die,
            "patterns_per_file": self.config.patterns_per_file,
            "total_patterns": self.config.patterns_per_die,
            "files": [
                {
                    "file_id": gf.file_id,
                    "file_name": gf.file_path.name,
                    "patterns": [asdict(p) for p in gf.patterns],
                }
                for gf in generated_files
            ],
        }
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        return generated_files
