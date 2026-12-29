#!/usr/bin/env python
"""Build artifacts/manifest.json from local .pt, .joblib, and .parquet files."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.artifacts.manifest import ARTIFACT_EXTENSIONS, validate_manifest  # noqa: E402

SKIP_DIR_NAMES = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache"}


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def classify(relative_posix: str) -> tuple[str, list[str], str]:
    path = relative_posix.replace("\\", "/")

    if path.startswith("backend/models/checkpoints/"):
        return (
            "Technique 1 versioned scheduler checkpoint used by the model registry and saved-model inference.",
            [
                "backend/app/techniques/scheduling/model_store.py",
                "backend/tests/test_model_registry.py",
            ],
            "optional",
        )
    if path.endswith("reports/technique1/ppo_explicit_march_pointer_experiment/explicit_march_pointer/policy_seed7.pt"):
        return (
            "Frozen PPO V2 explicit-March pointer checkpoint. Inference refuses a SHA256 mismatch.",
            [
                "backend/app/techniques/scheduling/ppo_v2_inference.py",
                "backend/tests/test_ppo_v2_dashboard_inference.py",
            ],
            "mandatory",
        )
    if path.endswith("reports/technique1/ppo_v2/ppo_experimental_power_and_controller_seed7.pt"):
        return (
            "Pinned PPO V2 critic-state checkpoint used only by critic-state tests.",
            ["backend/tests/test_ppo_critic_state.py"],
            "test-only",
        )
    if path.startswith("reports/technique1/ppo_") and path.endswith(".pt"):
        return (
            "Technique 1 PPO V1 per-seed policy checkpoint loaded by PPO schedule and seed evaluation.",
            [
                "backend/app/techniques/scheduling/engine.py",
                "backend/app/techniques/scheduling/model_store.py",
                "backend/tests/test_scheduling_engine.py",
                "backend/tests/test_model_registry.py",
            ],
            "mandatory",
        )
    if "/stage2b/primary_calibrators/" in path and path.endswith(".joblib"):
        return (
            "Technique 3 Stage 2B primary calibrator object required by Stage 2C cutoff transfer.",
            [
                "backend/app/techniques/risk_prediction/calibration_store.py",
                "backend/app/techniques/risk_prediction/stage2c_store.py",
                "backend/app/techniques/risk_prediction/cutoff_transfer.py",
                "backend/tests/test_technique3_stage2b_calibration.py",
                "backend/tests/test_technique3_stage2c_ensembling_transfer.py",
            ],
            "mandatory",
        )
    if path.startswith("data/PMIC Dataset/models/"):
        return (
            "Experimental PMIC / Technique 3 sklearn pipeline retained for offline generator and validation scripts.",
            [
                "data/PMIC Dataset/generator/",
                "data/PMIC Dataset/validation/",
            ],
            "optional",
        )
    if path.endswith("backend/data/technique3/stage2c/cutoff_ledger.parquet"):
        return (
            "Locked Stage 2C cutoff ledger. Governance verifies SHA256 against cutoff_ledger_sha256.json.",
            [
                "backend/app/techniques/risk_prediction/governance_service.py",
                "backend/app/techniques/risk_prediction/stage2c_store.py",
                "backend/tests/test_risk_prediction_governance_api.py",
            ],
            "mandatory",
        )
    if path.endswith("backend/data/technique3/stage2c/risk_tier_allocations.parquet"):
        return (
            "Locked Stage 2C population risk-tier allocations. Governance requires 72,721 rows.",
            [
                "backend/app/techniques/risk_prediction/governance_service.py",
                "backend/app/api/risk_governance.py",
            ],
            "mandatory",
        )
    if path.endswith("backend/data/technique3/stage2c/outer_test_evaluations.parquet"):
        return (
            "Locked Stage 2C outer-test evaluations used by cutoffs-and-tiers diagnostics.",
            [
                "backend/app/techniques/risk_prediction/governance_service.py",
                "backend/app/api/risk_governance.py",
            ],
            "mandatory",
        )
    if path.endswith("backend/data/technique3/stage2b/diagnostics/pooled_diagnostics.parquet"):
        return (
            "Stage 2B pooled calibration diagnostics for the nine evaluated model-health conditions.",
            [
                "backend/app/techniques/risk_prediction/governance_service.py",
                "backend/app/api/risk_governance.py",
            ],
            "mandatory",
        )
    if path.endswith("backend/data/technique3/stage2a/fit_ledger.parquet") or path.endswith(
        "backend/data/technique3/stage2b/calibration_fit_ledger.parquet"
    ):
        return (
            "Technique 3 fit ledger parquet required by Stage 2A/2B/2C stores and immutability audits.",
            [
                "backend/app/techniques/risk_prediction/prediction_store.py",
                "backend/app/techniques/risk_prediction/calibration_store.py",
                "backend/app/techniques/risk_prediction/stage2c_store.py",
            ],
            "mandatory",
        )
    if "/stage2a/predictions/" in path and path.endswith(".parquet"):
        return (
            "Stage 2A unensembled prediction parquet. Stage 2B requires exactly 60 of these files.",
            [
                "backend/app/techniques/risk_prediction/prediction_store.py",
                "backend/app/techniques/risk_prediction/calibration_store.py",
                "backend/app/techniques/risk_prediction/stage2c_store.py",
                "backend/tests/test_technique3_stage2a_training.py",
            ],
            "mandatory",
        )
    if "/stage2b/calibrated_predictions/" in path and path.endswith(".parquet"):
        return (
            "Stage 2B calibrated prediction parquet required by Stage 2C ensembling.",
            [
                "backend/app/techniques/risk_prediction/calibration_store.py",
                "backend/app/techniques/risk_prediction/stage2c_store.py",
                "backend/tests/test_technique3_stage2b_calibration.py",
            ],
            "mandatory",
        )
    if "/stage2c/ensembled_predictions/" in path and path.endswith(".parquet"):
        return (
            "Stage 2C ensembled nested or outer-test prediction parquet.",
            [
                "backend/app/techniques/risk_prediction/stage2c_store.py",
                "backend/tests/test_technique3_stage2c_ensembling_transfer.py",
            ],
            "mandatory",
        )
    if "/stage2c/archive/" in path and path.endswith(".parquet"):
        return (
            "Archived Stage 2C cutoff ledger retained for provenance. Live governance reads cutoff_ledger.parquet.",
            ["backend/data/technique3/stage2c/archive/"],
            "optional",
        )
    if "/technique3/" in path and path.endswith(".parquet"):
        return (
            "Technique 3 diagnostic parquet table used by Stage 2B/2C pipelines and tests.",
            [
                "backend/app/techniques/risk_prediction/calibration_store.py",
                "backend/app/techniques/risk_prediction/stage2c_store.py",
                "backend/tests/test_technique3_stage2b_calibration.py",
                "backend/tests/test_technique3_stage2c_ensembling_transfer.py",
            ],
            "mandatory",
        )
    raise ValueError(f"No classification rule for artifact {relative_posix}")


def iter_artifacts(root: Path) -> list[Path]:
    found: list[Path] = []
    if not root.is_dir():
        return found
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIR_NAMES for part in path.parts):
            continue
        if path.suffix.lower() in ARTIFACT_EXTENSIONS:
            found.append(path)
    return found


def resolve_source(project_root: Path, parquet_root: Path | None, relative: str) -> Path:
    local = project_root / relative
    if local.is_file():
        return local
    if parquet_root is not None:
        fallback = parquet_root / relative
        if fallback.is_file():
            return fallback
    raise FileNotFoundError(relative)


def collect_relative_paths(project_root: Path, parquet_root: Path | None) -> list[str]:
    relatives: set[str] = set()
    for path in iter_artifacts(project_root):
        relatives.add(path.relative_to(project_root).as_posix())
    if parquet_root is not None:
        technique3 = parquet_root / "backend" / "data" / "technique3"
        for path in iter_artifacts(technique3):
            if path.suffix.lower() == ".parquet":
                relatives.add(path.relative_to(parquet_root).as_posix())
    return sorted(relatives)


def build_manifest(project_root: Path, parquet_root: Path | None) -> dict:
    artifacts = []
    counts = {"pt": 0, "joblib": 0, "parquet": 0}
    missing: list[str] = []

    for relative in collect_relative_paths(project_root, parquet_root):
        try:
            source = resolve_source(project_root, parquet_root, relative)
        except FileNotFoundError:
            missing.append(relative)
            continue
        purpose, consumers, status = classify(relative)
        kind = Path(relative).suffix.lower().lstrip(".")
        counts[kind] += 1
        artifacts.append(
            {
                "path": relative,
                "kind": kind,
                "size_bytes": source.stat().st_size,
                "sha256": sha256_file(source),
                "purpose": purpose,
                "consumers": consumers,
                "status": status,
                "present_in_project": (project_root / relative).is_file(),
            }
        )

    if missing:
        raise SystemExit("Missing files needed to hash the manifest:\n" + "\n".join(missing))

    payload = {
        "schema_version": 1,
        "project": "MBIST-OPTIMIZER",
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "hash_algorithm": "sha256",
        "counts": counts,
        "notes": (
            "Binary artifacts are restored from a local bundle. "
            "This scoped package keeps Technique 1 scheduler checkpoints only."
        ),
        "artifacts": artifacts,
    }
    validate_manifest(payload)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument(
        "--parquet-root",
        type=Path,
        default=None,
        help="Optional read-only tree that still contains Technique 3 parquet files.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Manifest output path. Defaults to <project-root>/artifacts/manifest.json.",
    )
    args = parser.parse_args()

    project_root = args.project_root.resolve()
    parquet_root = args.parquet_root.resolve() if args.parquet_root else None
    output = args.output.resolve() if args.output else project_root / "artifacts" / "manifest.json"
    payload = build_manifest(project_root, parquet_root)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {output}")
    print(json.dumps(payload["counts"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
