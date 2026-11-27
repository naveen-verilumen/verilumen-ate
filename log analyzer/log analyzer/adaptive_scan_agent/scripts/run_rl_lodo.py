"""Run the offline leave-one-die-out bandit and write its report.

The canonical raw dataset is the renamed directory ``new logs 1k``.
``data/raw/logs_by_sv`` is an obsolete junction and is not opened.
Pass ``--ground-truth`` or set ``ADAPTIVE_SCAN_GROUND_TRUTH`` to use another
file. Every chosen file is checked against the pattern table and the
published Phase 2 signature before any training starts.

Fold lines are printed with flush so a redirected terminal shows them as each
fold finishes. ``reports/rl_policy_results.json`` and
``reports/rl_policy_report.md`` are replaced only after every fold succeeds.
``reports/rl_policy_run_status.json`` records the run id and whether that
pair of files belongs to this run.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from ml.dataset_paths import (
    GROUND_TRUTH_ENV,
    DatasetPairingError,
    canonical_ground_truth,
    verify_ground_truth,
)
from ml.phase3_data import load_catalog, project_root
from rl.evaluate import json_ready, render_report, run_lodo


def _emit(message: str) -> None:
    print(message, flush=True)


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(line_buffering=True)
        except (OSError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="Offline leave-one-die-out contextual bandit")
    parser.add_argument("--dataset-root", type=Path, default=None)
    parser.add_argument("--ground-truth", type=Path, default=None)
    args = parser.parse_args(argv)
    root = args.dataset_root or project_root()
    explicit = args.ground_truth
    if explicit is None and os.environ.get(GROUND_TRUTH_ENV):
        explicit = Path(os.environ[GROUND_TRUTH_ENV])
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report_dir = root / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    status_path = report_dir / "rl_policy_run_status.json"
    json_path = report_dir / "rl_policy_results.json"
    markdown_path = report_dir / "rl_policy_report.md"
    ground_truth: Path | None = None
    started = time.perf_counter()

    def write_status(status: str, detail: str | None = None) -> None:
        payload = {
            "run_id": run_id,
            "status": status,
            "ground_truth": None if ground_truth is None else str(ground_truth),
            "results_json": str(json_path),
            "results_markdown": str(markdown_path),
            "results_belong_to_this_run": status == "completed",
            "detail": detail,
        }
        status_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        _emit(f"rl run {run_id} status {status}")

    write_status("running")
    try:
        catalog, ground_truth = _load_catalog(root, explicit)
        write_status("running")
        results = run_lodo(catalog, progress=_emit)
        results["timing"]["total_seconds"] = time.perf_counter() - started
        results["run"] = {
            "run_id": run_id,
            "status": "completed",
            "ground_truth": str(ground_truth),
        }
        results["dataset"] = {
            "pattern_table": "data/processed/pattern_level.csv",
            "ground_truth": str(ground_truth),
            "note": (
                "Structured labels come from the accepted ground-truth sidecar. "
                "Compare outcomes come from pattern_level.csv. "
                "The canonical raw dataset is the renamed directory new logs 1k. "
                "data/raw/logs_by_sv is an obsolete junction and is not opened."
            ),
        }
        json_path.write_text(json.dumps(json_ready(results), indent=2), encoding="utf-8")
        markdown_path.write_text(render_report(results), encoding="utf-8")
        write_status("completed")
        _emit(str(json_path))
        _emit(str(markdown_path))
        _emit(str(results["decision"]["rl_for_production"]))
    except SystemExit as exc:
        write_status("failed", str(exc))
        raise
    except Exception as exc:
        write_status("failed", f"{type(exc).__name__}: {exc}")
        raise


def _load_catalog(root: Path, explicit: Path | None) -> tuple[object, Path]:
    from ml.dataset_paths import resolve_ground_truth

    chosen = explicit or resolve_ground_truth(root)
    pattern_table = root / "data" / "processed" / "pattern_level.csv"
    expected = root / "reports" / "phase2_target_analysis.json"
    manifest = chosen.parent / "manifest.json"
    try:
        if _is_obsolete_raw_path(chosen):
            raise FileNotFoundError(
                f"{chosen} is the obsolete logs_by_sv junction and is not a dataset root. "
                "The renamed dataset directory is 'new logs 1k'."
            )
        summary = verify_ground_truth(
            chosen,
            pattern_table,
            expected,
            manifest if manifest.is_file() else None,
        )
    except (DatasetPairingError, FileNotFoundError, json.JSONDecodeError) as exc:
        raise SystemExit(
            "Ground truth was not accepted: "
            f"{exc}. The canonical raw dataset is 'new logs 1k' "
            f"({canonical_ground_truth(root)}). "
            "This script does not open data/raw/logs_by_sv."
        ) from exc
    _emit(
        "ground truth accepted: "
        f"{summary['positives']} structured labels, "
        f"gap disagreements {summary['separation']['rows_where_sidecar_label_differs_from_fail_records_gap']}"
    )
    return load_catalog(root, ground_truth=chosen), chosen


def _is_obsolete_raw_path(path: Path) -> bool:
    parts = tuple(part.lower() for part in path.parts)
    return ("data", "raw", "logs_by_sv") == parts[-3:] or ("data", "raw", "logs_by_sv") == parts[-4:-1]


if __name__ == "__main__":
    main()
