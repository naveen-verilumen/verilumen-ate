"""Restore and verify local binary artifacts against the manifest."""

from __future__ import annotations

import hashlib
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from app.artifacts.manifest import ARTIFACT_EXTENSIONS, ManifestError, load_manifest

SKIP_DIR_NAMES = frozenset({".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache"})


@dataclass
class RestoreReport:
    """Outcome of a restore or verify-only pass."""

    restored: list[str] = field(default_factory=list)
    already_present: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    unexpected: list[str] = field(default_factory=list)
    mismatched: list[dict[str, Any]] = field(default_factory=list)
    bundle_missing: list[str] = field(default_factory=list)
    bundle_mismatched: list[dict[str, Any]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not (
            self.missing
            or self.unexpected
            or self.mismatched
            or self.bundle_missing
            or self.bundle_mismatched
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "restored": self.restored,
            "already_present": self.already_present,
            "missing": self.missing,
            "unexpected": self.unexpected,
            "mismatched": self.mismatched,
            "bundle_missing": self.bundle_missing,
            "bundle_mismatched": self.bundle_mismatched,
        }


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def _safe_join(root: Path, relative: str) -> Path:
    root_resolved = root.resolve()
    candidate = (root_resolved / relative).resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError as exc:
        raise ManifestError(f"Refusing path outside root: {relative}") from exc
    return candidate


def _iter_project_artifacts(project_root: Path) -> Iterable[Path]:
    for path in project_root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIR_NAMES for part in path.parts):
            continue
        if path.suffix.lower() in ARTIFACT_EXTENSIONS:
            yield path


def _mismatch_record(path: str, expected: dict[str, Any], actual_size: int | None, actual_sha: str | None) -> dict[str, Any]:
    return {
        "path": path,
        "expected_size_bytes": expected["size_bytes"],
        "actual_size_bytes": actual_size,
        "expected_sha256": expected["sha256"],
        "actual_sha256": actual_sha,
    }


def _inspect_file(path: Path, entry: dict[str, Any]) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    actual_size = path.stat().st_size
    actual_sha = sha256_file(path)
    if actual_size != entry["size_bytes"] or actual_sha != entry["sha256"]:
        return _mismatch_record(entry["path"], entry, actual_size, actual_sha)
    return None


def verify_artifacts(
    project_root: Path | str,
    manifest_path: Path | str,
    *,
    require_optional: bool = True,
) -> RestoreReport:
    """Verify existence, size, and SHA256 of manifested artifacts in the project tree."""
    root = Path(project_root).resolve()
    manifest = load_manifest(manifest_path)
    report = RestoreReport()
    expected_paths = {entry["path"] for entry in manifest["artifacts"]}

    for entry in manifest["artifacts"]:
        dest = _safe_join(root, entry["path"])
        required = require_optional or entry["status"] == "mandatory"
        if not dest.is_file():
            if required:
                report.missing.append(entry["path"])
            continue
        mismatch = _inspect_file(dest, entry)
        if mismatch:
            report.mismatched.append(mismatch)
        else:
            report.already_present.append(entry["path"])

    for found in _iter_project_artifacts(root):
        relative = found.relative_to(root).as_posix()
        if relative not in expected_paths:
            report.unexpected.append(relative)

    report.missing.sort()
    report.unexpected.sort()
    report.already_present.sort()
    report.mismatched.sort(key=lambda item: item["path"])
    return report


def restore_artifacts(
    project_root: Path | str,
    bundle_path: Path | str,
    manifest_path: Path | str,
    *,
    verify_only: bool = False,
    require_optional: bool = True,
) -> RestoreReport:
    """Copy missing or mismatched artifacts from a local bundle, then verify the tree."""
    root = Path(project_root).resolve()
    bundle = Path(bundle_path).resolve()
    if not bundle.is_dir():
        raise ManifestError(f"Artifact bundle directory missing at {bundle}")

    manifest = load_manifest(manifest_path)
    report = RestoreReport()

    expected_paths = {entry["path"] for entry in manifest["artifacts"]}
    for found in bundle.rglob("*"):
        if not found.is_file():
            continue
        if found.suffix.lower() not in ARTIFACT_EXTENSIONS:
            continue
        relative = found.relative_to(bundle).as_posix()
        if relative not in expected_paths:
            report.unexpected.append(f"bundle:{relative}")

    if not verify_only:
        for entry in manifest["artifacts"]:
            source = _safe_join(bundle, entry["path"])
            dest = _safe_join(root, entry["path"])
            required = require_optional or entry["status"] == "mandatory"

            if dest.is_file() and _inspect_file(dest, entry) is None:
                report.already_present.append(entry["path"])
                continue

            if source.is_file():
                source_mismatch = _inspect_file(source, entry)
                if source_mismatch:
                    report.bundle_mismatched.append(source_mismatch)
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, dest)
                report.restored.append(entry["path"])
                continue

            if required:
                report.bundle_missing.append(entry["path"])

    verified = verify_artifacts(root, manifest_path, require_optional=require_optional)
    report.missing = verified.missing
    report.mismatched = verified.mismatched
    report.unexpected.extend(path for path in verified.unexpected if path not in report.unexpected)
    if verify_only:
        report.already_present = verified.already_present
    else:
        present = set(verified.already_present)
        report.already_present = sorted(path for path in report.already_present if path in present)

    report.restored.sort()
    report.already_present.sort()
    report.missing.sort()
    report.unexpected.sort()
    report.bundle_missing.sort()
    report.mismatched.sort(key=lambda item: item["path"])
    report.bundle_mismatched.sort(key=lambda item: item["path"])
    return report
