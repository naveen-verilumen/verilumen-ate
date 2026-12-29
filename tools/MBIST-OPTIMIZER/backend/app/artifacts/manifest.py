"""Machine-readable artifact manifest loading and validation."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT

ARTIFACT_EXTENSIONS = (".pt", ".joblib", ".parquet")
ALLOWED_STATUS = frozenset({"mandatory", "optional", "test-only"})
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
REQUIRED_FIELDS = ("path", "kind", "size_bytes", "sha256", "purpose", "consumers", "status")


class ManifestError(ValueError):
    """The artifact manifest is missing, unreadable, or invalid."""


def default_manifest_path(project_root: Path | None = None) -> Path:
    root = Path(project_root) if project_root is not None else PROJECT_ROOT
    return root / "artifacts" / "manifest.json"


def _is_relative_posix_path(value: str) -> bool:
    if not value or value.startswith("/") or value.startswith("\\"):
        return False
    if ":" in value.split("/")[0]:
        return False
    parts = Path(value).as_posix().split("/")
    return ".." not in parts and "" not in parts


def validate_manifest(payload: Any) -> dict[str, Any]:
    """Validate a decoded manifest payload and return it unchanged if valid."""
    if not isinstance(payload, dict):
        raise ManifestError("Manifest root must be a JSON object.")

    if payload.get("schema_version") != 1:
        raise ManifestError("Manifest schema_version must be 1.")

    artifacts = payload.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts:
        raise ManifestError("Manifest artifacts must be a non-empty list.")

    seen: set[str] = set()
    counts = {"pt": 0, "joblib": 0, "parquet": 0}

    for index, item in enumerate(artifacts):
        if not isinstance(item, dict):
            raise ManifestError(f"Artifact entry {index} must be an object.")
        missing = [field for field in REQUIRED_FIELDS if field not in item]
        if missing:
            raise ManifestError(f"Artifact entry {index} is missing fields: {', '.join(missing)}.")

        path = item["path"]
        if not isinstance(path, str) or not _is_relative_posix_path(path):
            raise ManifestError(f"Artifact entry {index} has an invalid relative path.")
        if path in seen:
            raise ManifestError(f"Duplicate artifact path: {path}")
        seen.add(path)

        suffix = Path(path).suffix.lower()
        if suffix not in ARTIFACT_EXTENSIONS:
            raise ManifestError(f"Artifact {path} is not a .pt, .joblib, or .parquet file.")

        kind = item["kind"]
        expected_kind = suffix.lstrip(".")
        if kind != expected_kind:
            raise ManifestError(f"Artifact {path} kind {kind!r} does not match extension {expected_kind!r}.")
        counts[expected_kind] += 1

        size_bytes = item["size_bytes"]
        if not isinstance(size_bytes, int) or size_bytes < 0:
            raise ManifestError(f"Artifact {path} size_bytes must be a non-negative integer.")

        sha256 = item["sha256"]
        if not isinstance(sha256, str) or not SHA256_RE.fullmatch(sha256):
            raise ManifestError(f"Artifact {path} sha256 must be a lowercase 64-character hex digest.")

        purpose = item["purpose"]
        if not isinstance(purpose, str) or not purpose.strip():
            raise ManifestError(f"Artifact {path} purpose must be a non-empty string.")

        consumers = item["consumers"]
        if not isinstance(consumers, list) or not consumers or not all(isinstance(c, str) and c.strip() for c in consumers):
            raise ManifestError(f"Artifact {path} consumers must be a non-empty list of strings.")

        status = item["status"]
        if status not in ALLOWED_STATUS:
            raise ManifestError(f"Artifact {path} status must be mandatory, optional, or test-only.")

    recorded_counts = payload.get("counts")
    if recorded_counts is not None:
        if not isinstance(recorded_counts, dict):
            raise ManifestError("Manifest counts must be an object.")
        for kind, expected in counts.items():
            if recorded_counts.get(kind) != expected:
                raise ManifestError(
                    f"Manifest counts.{kind} is {recorded_counts.get(kind)!r}, expected {expected}."
                )

    return payload


def load_manifest(path: Path | str) -> dict[str, Any]:
    """Load and validate a manifest from disk."""
    manifest_path = Path(path)
    if not manifest_path.is_file():
        raise ManifestError(f"Manifest file missing at {manifest_path}")
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ManifestError(f"Manifest is not valid JSON: {exc}") from exc
    return validate_manifest(payload)
