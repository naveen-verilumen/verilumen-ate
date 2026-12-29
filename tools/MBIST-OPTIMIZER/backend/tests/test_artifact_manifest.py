"""Manifest validation tests using temporary fixtures."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from app.artifacts.manifest import ManifestError, load_manifest, validate_manifest
from app.core.config import PROJECT_ROOT


def _entry(path: str, payload: bytes, status: str = "mandatory") -> dict:
    return {
        "path": path,
        "kind": Path(path).suffix.lstrip("."),
        "size_bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "purpose": "Fixture artifact for manifest validation.",
        "consumers": ["backend/tests/test_artifact_manifest.py"],
        "status": status,
    }


def _manifest(entries: list[dict]) -> dict:
    counts = {"pt": 0, "joblib": 0, "parquet": 0}
    for entry in entries:
        counts[entry["kind"]] += 1
    return {
        "schema_version": 1,
        "project": "MBIST-OPTIMIZER",
        "counts": counts,
        "artifacts": entries,
    }


def test_validate_manifest_accepts_complete_fixture():
    payload = _manifest(
        [
            _entry("reports/technique1/ppo_configured_seed7.pt", b"checkpoint"),
            _entry("backend/data/technique3/stage2b/primary_calibrators/LightGBM/a.joblib", b"cal"),
            _entry("backend/data/technique3/stage2c/cutoff_ledger.parquet", b"ledger", status="mandatory"),
        ]
    )
    validated = validate_manifest(payload)
    assert validated["counts"]["parquet"] == 1
    assert len(validated["artifacts"]) == 3


def test_validate_manifest_rejects_missing_field():
    entry = _entry("reports/technique1/ppo_configured_seed7.pt", b"checkpoint")
    del entry["sha256"]
    with pytest.raises(ManifestError, match="missing fields"):
        validate_manifest(_manifest([entry]))


def test_validate_manifest_rejects_duplicate_path():
    entry = _entry("reports/technique1/ppo_configured_seed7.pt", b"checkpoint")
    with pytest.raises(ManifestError, match="Duplicate artifact path"):
        validate_manifest(_manifest([entry, dict(entry)]))


def test_validate_manifest_rejects_bad_sha256():
    entry = _entry("reports/technique1/ppo_configured_seed7.pt", b"checkpoint")
    entry["sha256"] = "not-a-digest"
    with pytest.raises(ManifestError, match="sha256"):
        validate_manifest(_manifest([entry]))


def test_validate_manifest_rejects_count_mismatch():
    payload = _manifest([_entry("reports/technique1/ppo_configured_seed7.pt", b"checkpoint")])
    payload["counts"]["pt"] = 99
    with pytest.raises(ManifestError, match="counts.pt"):
        validate_manifest(payload)


def test_load_manifest_from_temp_file(tmp_path: Path):
    payload = _manifest([_entry("reports/technique1/ppo_configured_seed7.pt", b"checkpoint")])
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    loaded = load_manifest(path)
    assert loaded["artifacts"][0]["path"].endswith(".pt")


def test_project_manifest_is_valid():
    manifest_path = PROJECT_ROOT / "artifacts" / "manifest.json"
    loaded = load_manifest(manifest_path)
    assert loaded["counts"] == {"pt": 33, "joblib": 0, "parquet": 0}
    checkpoint = next(
        item
        for item in loaded["artifacts"]
        if item["path"]
        == "reports/technique1/ppo_explicit_march_pointer_experiment/explicit_march_pointer/policy_seed7.pt"
    )
    assert checkpoint["status"] == "mandatory"
    assert checkpoint["size_bytes"] > 0
    assert checkpoint["consumers"]
