import csv
import json
from pathlib import Path

import pytest

from ml.dataset_paths import (
    DatasetPairingError,
    classify_path,
    raw_dataset_root,
    resolve_ground_truth,
    verify_ground_truth,
)
from ml.phase3_data import load_catalog, project_root


def _write_pair(root: Path, *, drop_pattern: int | None = None, bad_quality: bool = False) -> tuple[Path, Path]:
    truth_dir = root / "sidecar"
    truth_dir.mkdir()
    processed = root / "data" / "processed"
    processed.mkdir(parents=True)
    failed = [pattern_id for pattern_id in range(1, 36) if pattern_id != drop_pattern]
    truth = {
        "LOT_1_Center": {
            "DIE_01": {"quality": "FAIL" if bad_quality else "GOOD", "source_die": "good_die_1"},
            "DIE_04": {
                "quality": "FAIL",
                "source_die": "fail_die_1",
                "failed_patterns": failed,
            },
        }
    }
    truth_path = truth_dir / "ground_truth.json"
    truth_path.write_text(json.dumps(truth), encoding="utf-8")
    table = processed / "pattern_level.csv"
    with table.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["lot_id", "die_id", "pattern_id", "fail_records"])
        writer.writeheader()
        for pattern_id in range(1, 201):
            writer.writerow(
                {
                    "lot_id": "LOT_1_Center",
                    "die_id": "DIE_01_GOOD",
                    "pattern_id": pattern_id,
                    "fail_records": (pattern_id % 12) + 1,
                }
            )
            writer.writerow(
                {
                    "lot_id": "LOT_1_Center",
                    "die_id": "DIE_04_FAIL",
                    "pattern_id": pattern_id,
                    "fail_records": 13 if pattern_id <= 35 else 0,
                }
            )
    return truth_path, table


def _expected(root: Path) -> Path:
    payload = {
        "rows": 400,
        "positives": 35,
        "negatives": 365,
        "good_dies": 1,
        "fail_dies": 1,
        "positives_per_fail_die": [35],
        "positives_per_good_die": [0],
        "filename_quality_mismatches": [],
        "separation": {
            "good_background_fail_records_max": 12,
            "fail_unlisted_fail_records_max": 0,
            "structured_fail_records_min": 13,
            "gap_holds": True,
            "rows_where_sidecar_label_differs_from_fail_records_gap": 0,
        },
    }
    path = root / "expected.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_missing_canonical_ground_truth_fails_without_searching(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="ground_truth.json"):
        load_catalog(tmp_path)
    assert resolve_ground_truth(tmp_path, env="") == raw_dataset_root(tmp_path, env="") / "ground_truth.json"


def test_explicit_ground_truth_path_loads_when_the_canonical_file_is_missing(tmp_path: Path) -> None:
    truth, _table = _write_pair(tmp_path)
    catalog = load_catalog(tmp_path, ground_truth=truth)
    assert catalog.n_dies == 2
    assert int(catalog.label.sum()) == 35
    assert resolve_ground_truth(tmp_path, explicit=truth, env="ignored") == truth


def test_mismatched_sidecar_is_rejected_with_a_pairing_error(tmp_path: Path) -> None:
    truth, table = _write_pair(tmp_path, drop_pattern=1)
    with pytest.raises(DatasetPairingError, match="does not match"):
        verify_ground_truth(truth, table, _expected(tmp_path))


def test_quality_mismatch_is_rejected(tmp_path: Path) -> None:
    truth, table = _write_pair(tmp_path, bad_quality=True)
    with pytest.raises(DatasetPairingError, match="quality"):
        verify_ground_truth(truth, table, _expected(tmp_path))


def test_a_matching_explicit_sidecar_is_accepted(tmp_path: Path) -> None:
    truth, table = _write_pair(tmp_path)
    summary = verify_ground_truth(truth, table, _expected(tmp_path))
    assert summary["positives"] == 35
    assert summary["separation"]["rows_where_sidecar_label_differs_from_fail_records_gap"] == 0


def test_path_classification_does_not_require_a_directory_listing(tmp_path: Path) -> None:
    assert classify_path(tmp_path)["kind"] == "directory"
    assert classify_path(tmp_path / "absent")["kind"] == "missing"


def test_canonical_root_is_the_renamed_dataset_and_not_the_junction() -> None:
    root = raw_dataset_root(project_root(), env="")
    assert root.name == "new logs 1k"
    assert "logs_by_sv" not in root.parts
    truth = root / "ground_truth.json"
    assert truth.is_file()
    assert resolve_ground_truth(project_root(), env="") == truth


def test_obsolete_junction_path_is_rejected_without_listing(tmp_path: Path) -> None:
    junction = tmp_path / "data" / "raw" / "logs_by_sv"
    with pytest.raises(FileNotFoundError, match="obsolete"):
        raw_dataset_root(tmp_path, env=str(junction))


def test_supplied_sidecar_matches_the_published_pattern_table_signature() -> None:
    root = project_root()
    sidecar = raw_dataset_root(root, env="") / "ground_truth.json"
    manifest = sidecar.parent / "manifest.json"
    if not sidecar.is_file():
        pytest.fail(f"cannot verify a fallback ground truth because {sidecar} is not a file")
    summary = verify_ground_truth(
        sidecar,
        root / "data" / "processed" / "pattern_level.csv",
        root / "reports" / "phase2_target_analysis.json",
        manifest if manifest.is_file() else None,
    )
    assert summary["positives"] == 945
    assert summary["separation"]["rows_where_sidecar_label_differs_from_fail_records_gap"] == 0
    assert summary["manifest"]["manifest_failing_patterns_are_structured_labels"] is False


def _script():
    import importlib.util

    path = project_root() / "scripts" / "run_rl_lodo.py"
    spec = importlib.util.spec_from_file_location("run_rl_lodo_under_test", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _publish_expected(root: Path) -> None:
    _expected(root)
    reports = root / "reports"
    reports.mkdir(exist_ok=True)
    (reports / "phase2_target_analysis.json").write_text((root / "expected.json").read_text(encoding="utf-8"), encoding="utf-8")


def test_cli_missing_ground_truth_exits_without_a_report(tmp_path: Path) -> None:
    script = _script()
    with pytest.raises(SystemExit, match="was not accepted"):
        script.main(["--dataset-root", str(tmp_path)])
    status = json.loads((tmp_path / "reports" / "rl_policy_run_status.json").read_text(encoding="utf-8"))
    assert status["status"] == "failed"
    assert status["results_belong_to_this_run"] is False
    assert not (tmp_path / "reports" / "rl_policy_results.json").exists()


def test_cli_rejects_a_mismatched_sidecar_and_keeps_the_previous_report(tmp_path: Path) -> None:
    truth, _table = _write_pair(tmp_path, drop_pattern=1)
    _publish_expected(tmp_path)
    previous = tmp_path / "reports" / "rl_policy_results.json"
    previous.write_text('{"status": "older-run"}', encoding="utf-8")
    script = _script()
    with pytest.raises(SystemExit, match="was not accepted"):
        script.main(["--dataset-root", str(tmp_path), "--ground-truth", str(truth)])
    assert previous.read_text(encoding="utf-8") == '{"status": "older-run"}'
    status = json.loads((tmp_path / "reports" / "rl_policy_run_status.json").read_text(encoding="utf-8"))
    assert status["status"] == "failed"
    assert status["results_belong_to_this_run"] is False


def test_cli_publishes_reports_only_after_a_completed_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    truth, _table = _write_pair(tmp_path)
    _publish_expected(tmp_path)
    script = _script()

    def fake_run_lodo(catalog, configs=None, progress=None):
        assert catalog.n_dies == 2
        if progress is not None:
            progress("rl lodo fold 1/2 holdout 0 started elapsed_seconds=0.0")
            progress("rl lodo fold 1/2 holdout 0 completed elapsed_seconds=0.1")
        return {"decision": {"rl_for_production": "reject"}, "timing": {}}

    monkeypatch.setattr(script, "run_lodo", fake_run_lodo)
    monkeypatch.setattr(script, "render_report", lambda results: f"Run {results['run']['run_id']}: completed.\n")
    script.main(["--dataset-root", str(tmp_path), "--ground-truth", str(truth)])
    payload = json.loads((tmp_path / "reports" / "rl_policy_results.json").read_text(encoding="utf-8"))
    status = json.loads((tmp_path / "reports" / "rl_policy_run_status.json").read_text(encoding="utf-8"))
    assert payload["run"]["status"] == "completed"
    assert payload["run"]["run_id"] == status["run_id"]
    assert status["status"] == "completed"
    assert status["results_belong_to_this_run"] is True
    assert "completed" in (tmp_path / "reports" / "rl_policy_report.md").read_text(encoding="utf-8")
