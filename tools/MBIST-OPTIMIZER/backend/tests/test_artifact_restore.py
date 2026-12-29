"""Restore and verification tests using temporary artifact fixtures."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from app.artifacts.restore import restore_artifacts, verify_artifacts


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _write_manifest(path: Path, files: dict[str, bytes], status: str = "mandatory") -> None:
    artifacts = []
    counts = {"pt": 0, "joblib": 0, "parquet": 0}
    for relative, payload in files.items():
        kind = Path(relative).suffix.lstrip(".")
        counts[kind] += 1
        artifacts.append(
            {
                "path": relative,
                "kind": kind,
                "size_bytes": len(payload),
                "sha256": _sha(payload),
                "purpose": "Temporary restore fixture.",
                "consumers": ["backend/tests/test_artifact_restore.py"],
                "status": status,
            }
        )
    path.write_text(
        json.dumps({"schema_version": 1, "counts": counts, "artifacts": artifacts}),
        encoding="utf-8",
    )


def test_restore_copies_missing_files_and_verifies(tmp_path: Path):
    project = tmp_path / "project"
    bundle = tmp_path / "bundle"
    files = {
        "reports/technique1/ppo_configured_seed7.pt": b"policy-bytes",
        "backend/data/technique3/stage2c/cutoff_ledger.parquet": b"parquet-bytes",
    }
    for relative, payload in files.items():
        source = bundle / relative
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(payload)

    manifest = tmp_path / "manifest.json"
    _write_manifest(manifest, files)

    report = restore_artifacts(project, bundle, manifest)
    assert report.ok
    assert set(report.restored) == set(files)
    for relative, payload in files.items():
        dest = project / relative
        assert dest.is_file()
        assert dest.read_bytes() == payload
        assert dest.stat().st_size == len(payload)
        assert hashlib.sha256(dest.read_bytes()).hexdigest() == _sha(payload)


def test_restore_reports_checksum_mismatch(tmp_path: Path):
    project = tmp_path / "project"
    bundle = tmp_path / "bundle"
    relative = "backend/data/technique3/stage2c/cutoff_ledger.parquet"
    expected = b"correct-bytes"
    bundle_file = bundle / relative
    bundle_file.parent.mkdir(parents=True, exist_ok=True)
    bundle_file.write_bytes(expected)

    dest = project / relative
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(b"tampered-bytes")

    manifest = tmp_path / "manifest.json"
    _write_manifest(manifest, {relative: expected})

    report = restore_artifacts(project, bundle, manifest)
    assert report.ok
    assert relative in report.restored
    assert dest.read_bytes() == expected

    dest.write_bytes(b"tampered-again")
    verify = verify_artifacts(project, manifest)
    assert not verify.ok
    assert verify.mismatched[0]["path"] == relative
    assert verify.mismatched[0]["actual_sha256"] != verify.mismatched[0]["expected_sha256"]


def test_restore_reports_missing_and_bundle_mismatch(tmp_path: Path):
    project = tmp_path / "project"
    bundle = tmp_path / "bundle"
    relative = "reports/technique1/ppo_configured_seed7.pt"
    expected = b"good-checkpoint"
    bundle_file = bundle / relative
    bundle_file.parent.mkdir(parents=True, exist_ok=True)
    bundle_file.write_bytes(b"wrong-checkpoint")

    manifest = tmp_path / "manifest.json"
    _write_manifest(manifest, {relative: expected})

    report = restore_artifacts(project, bundle, manifest)
    assert not report.ok
    assert relative in report.missing
    assert report.bundle_mismatched[0]["path"] == relative
    assert not (project / relative).is_file()


def test_restore_reports_unexpected_project_and_bundle_files(tmp_path: Path):
    project = tmp_path / "project"
    bundle = tmp_path / "bundle"
    relative = "reports/technique1/ppo_configured_seed7.pt"
    payload = b"policy-bytes"
    for root in (project, bundle):
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)

    extra_project = project / "reports/technique1/unexpected.pt"
    extra_project.write_bytes(b"extra")
    extra_bundle = bundle / "reports/technique1/also_unexpected.pt"
    extra_bundle.write_bytes(b"extra-bundle")

    manifest = tmp_path / "manifest.json"
    _write_manifest(manifest, {relative: payload})

    report = restore_artifacts(project, bundle, manifest)
    assert not report.ok
    assert "reports/technique1/unexpected.pt" in report.unexpected
    assert "bundle:reports/technique1/also_unexpected.pt" in report.unexpected
