"""Discover lot and die logs without reading ground-truth files."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from utils.errors import Issue

LOT_DIR_RE = re.compile(r"^LOT_(\d+)_(.+)$")
DIE_FILE_RE = re.compile(r"^DIE_(\d{2})_(GOOD|FAIL)\.log$")
DIE_ID_RE = re.compile(r"^DIE_(\d{2})_(GOOD|FAIL)$")

IGNORED_FILE_NAMES = {
    "ground_truth.json",
    "manifest.json",
    "generation_config.json",
}


@dataclass(frozen=True)
class DieLogRef:
    lot_id: str
    die_id: str
    die_type: str
    path: Path

    @property
    def die_number(self) -> int:
        match = DIE_ID_RE.match(self.die_id)
        if match is None:
            raise ValueError(f"Unrecognized die id: {self.die_id}")
        return int(match.group(1))


def header_lot_id(lot_id: str) -> str:
    match = LOT_DIR_RE.match(lot_id)
    if match is None:
        raise ValueError(f"Unrecognized lot id: {lot_id}")
    return f"LOT_{match.group(1)}"


def expected_defect_type(lot_id: str) -> str:
    match = LOT_DIR_RE.match(lot_id)
    if match is None:
        raise ValueError(f"Unrecognized lot id: {lot_id}")
    return match.group(2).upper().replace("-", "_")


def expected_die_label(die_id: str) -> str:
    """Filename DIE_04_FAIL corresponds to header label fail_die_1."""

    match = DIE_ID_RE.match(die_id)
    if match is None:
        raise ValueError(f"Unrecognized die id: {die_id}")
    number = int(match.group(1))
    kind = match.group(2)
    if kind == "GOOD":
        return f"good_die_{number}"
    return f"fail_die_{number - 3}"


def discover_logs(raw_root: Path) -> tuple[list[DieLogRef], list[Issue]]:
    """Inventory ``.log`` files. JSON sidecars are ignored and never parsed."""

    from ml.dataset_paths import listing_blocked

    issues: list[Issue] = []
    blocked = listing_blocked(raw_root)
    if blocked is not None:
        issues.append(Issue(code="DATASET_ROOT_UNAVAILABLE", message=blocked))
        return [], issues
    if not raw_root.is_dir():
        issues.append(
            Issue(
                code="DATASET_ROOT_MISSING",
                message=f"Dataset root does not exist: {raw_root}",
            )
        )
        return [], issues

    refs: list[DieLogRef] = []
    lot_dirs = sorted(path for path in raw_root.iterdir() if path.is_dir())
    if not lot_dirs:
        issues.append(
            Issue(code="NO_LOTS", message=f"No lot directories found in {raw_root}")
        )

    for lot_dir in lot_dirs:
        if LOT_DIR_RE.match(lot_dir.name) is None:
            issues.append(
                Issue(
                    code="UNEXPECTED_DIRECTORY",
                    message=f"Directory name does not match LOT_<n>_<name>: {lot_dir.name}",
                )
            )
            continue
        for entry in sorted(lot_dir.iterdir()):
            if entry.is_dir():
                issues.append(
                    Issue(
                        code="UNEXPECTED_DIRECTORY",
                        message=f"Unexpected subdirectory: {entry}",
                    )
                )
                continue
            if entry.suffix.lower() == ".json" or entry.name in IGNORED_FILE_NAMES:
                continue
            match = DIE_FILE_RE.match(entry.name)
            if match is None:
                issues.append(
                    Issue(
                        code="UNEXPECTED_FILE",
                        message=f"File is not a DIE_XX_GOOD/FAIL log: {entry}",
                    )
                )
                continue
            die_type = match.group(2)
            refs.append(
                DieLogRef(
                    lot_id=lot_dir.name,
                    die_id=entry.stem,
                    die_type=die_type,
                    path=entry,
                )
            )

    for entry in sorted(raw_root.iterdir()):
        if entry.is_file() and entry.name not in IGNORED_FILE_NAMES:
            issues.append(
                Issue(
                    code="UNEXPECTED_FILE",
                    message=f"Unexpected file in dataset root: {entry.name}",
                )
            )
    return refs, issues
