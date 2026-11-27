"""Discovery tests.

Synthetic logs check the scanner itself. The supplied dataset is checked
against reports/data_discovery.json and by re-reading every raw log header.
"""

from pathlib import Path

import json
import pytest

from discovery.inventory import uniqueness_report
from discovery.scan_log import scan_log
from ml.dataset_paths import raw_dataset_root

ROOT = Path(__file__).resolve().parents[1]
DISCOVERY_JSON = ROOT / "reports" / "data_discovery.json"


def _log_under_configured_root(row: dict, dataset_root: Path) -> Path:
    """Join the discovery lot and file name onto the configured raw root."""
    return dataset_root / row["parent_name"] / row["file_name"]


def _write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def _pair(pattern: int, vector: int, cycle: int, expected: str, received: str, status: str) -> str:
    return (
        f"Pattern name [patterns.pat_scan_{pattern}] Site[1] "
        f"Status[{status}] Cycle[{cycle}] Vector[{vector}]\n"
        f"ExpectedStateChar[{expected}] ReceivedStateChar[{received}]\n"
    )


def _mini_log(pairs: str, *, die_label: str = "good_die_1", lot: str = "LOT_1") -> str:
    return (
        "==============================================================\n"
        "                AUTOMATIC TEST EQUIPMENT LOG\n"
        "==============================================================\n"
        "\n"
        f"LOT_ID             : {lot}\n"
        f"DIE_LABEL          : {die_label}\n"
        "DEFECT_TYPE        : CENTER\n"
        "\n"
        f"{pairs}"
        "[message:10:ScanTestLong] Executing test suite done: Main.Scan.ScanTestLong\n"
    )


def test_scanner_measures_pattern_vector_and_compare_counts(tmp_path: Path) -> None:
    pairs = "".join(
        _pair(pattern, vector, (pattern - 1) * 10 + (vector - 1) * 2 + offset, "H", "H", "PASS")
        for pattern in (1, 2)
        for vector in (1, 2)
        for offset in (1, 2)
    )
    path = tmp_path / "DIE_01_GOOD.log"
    _write(path, _mini_log(pairs))
    scanned = scan_log(path)
    assert scanned["issue_count"] == 0
    assert scanned["pattern_count"] == 2
    assert scanned["pattern_ids"] == [1, 2]
    assert scanned["pattern_ids_contiguous"] is True
    assert scanned["vector_ids"] == [1, 2]
    assert scanned["records_per_vector_unique"] == [2]
    assert scanned["records_per_pattern_unique"] == [4]
    assert scanned["compare_count"] == 8
    assert scanned["cycle_strides_between_consecutive_pattern_ids"] == [10]
    assert scanned["state_tokens"] == {"H": 16}
    assert scanned["status_tokens"] == {"PASS": 8}
    assert scanned["pass_and_equal"] == 8
    assert scanned["fail_and_mismatch"] == 0


def test_whitespace_variation_is_accepted(tmp_path: Path) -> None:
    text = _mini_log(
        "Pattern   name   [patterns.pat_scan_1]   Site[ 1 ]   "
        "Status[ PASS ]   Cycle[ 4 ]   Vector[ 2 ]\n"
        "ExpectedStateChar[ H ]   ReceivedStateChar[ H ]\n"
    )
    path = tmp_path / "spaced.log"
    _write(path, text)
    scanned = scan_log(path)
    assert scanned["issue_count"] == 0
    assert scanned["compare_count"] == 1
    assert scanned["pattern_ids"] == [1]
    assert scanned["vector_ids"] == [2]


def test_x_state_is_counted_and_not_rewritten(tmp_path: Path) -> None:
    path = tmp_path / "x.log"
    _write(path, _mini_log(_pair(1, 1, 1, "X", "L", "FAIL")))
    scanned = scan_log(path)
    assert scanned["state_tokens"] == {"X": 1, "L": 1}
    assert scanned["fail_and_mismatch"] == 1
    assert "X" in path.read_text(encoding="utf-8")


def test_status_semantics_detect_disagreement(tmp_path: Path) -> None:
    pairs = _pair(1, 1, 1, "H", "L", "PASS") + _pair(1, 1, 2, "H", "H", "FAIL")
    path = tmp_path / "disagree.log"
    _write(path, _mini_log(pairs))
    scanned = scan_log(path)
    assert scanned["pass_and_mismatch"] == 1
    assert scanned["fail_and_equal"] == 1
    assert scanned["failing_pattern_ids_by_status"] == [1]
    assert scanned["failing_pattern_ids_by_mismatch"] == [1]


def test_other_status_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "ignore.log"
    _write(path, _mini_log(_pair(1, 1, 1, "H", "H", "IGNORE")))
    scanned = scan_log(path)
    assert scanned["other_status"] == 1
    assert scanned["status_tokens"] == {"IGNORE": 1}


def test_duplicate_compare_slot_is_reported(tmp_path: Path) -> None:
    pair = _pair(1, 1, 5, "L", "L", "PASS")
    path = tmp_path / "duplicate.log"
    _write(path, _mini_log(pair + pair))
    scanned = scan_log(path)
    assert scanned["duplicate_slots"] == 1
    assert scanned["issue_count"] >= 1
    assert any("duplicate" in issue for issue in scanned["issues"])


def test_missing_pattern_id_is_reported(tmp_path: Path) -> None:
    pairs = _pair(1, 1, 1, "H", "H", "PASS") + _pair(3, 1, 20, "H", "H", "PASS")
    path = tmp_path / "gap.log"
    _write(path, _mini_log(pairs))
    scanned = scan_log(path)
    assert scanned["pattern_ids_contiguous"] is False
    assert scanned["missing_pattern_ids"] == [2]


def test_malformed_pattern_line_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "bad.log"
    _write(path, _mini_log("this is not a compare record\n"))
    scanned = scan_log(path)
    assert scanned["compare_count"] == 0
    assert scanned["issue_count"] >= 1


def test_identity_keys_detect_repeated_die_label() -> None:
    rows = [
        {
            "path": "a",
            "filename_die": "DIE_01",
            "filename_stem": "DIE_01_GOOD",
            "header_die_label": "good_die_1",
            "header_lot_id": "LOT_1",
            "parent_name": "LOT_1_Center",
            "file_name": "DIE_01_GOOD.log",
            "wafer_x": "1",
            "wafer_y": "2",
            "die_row": "3",
            "die_col": "4",
        },
        {
            "path": "b",
            "filename_die": "DIE_01",
            "filename_stem": "DIE_01_GOOD",
            "header_die_label": "good_die_1",
            "header_lot_id": "LOT_2",
            "parent_name": "LOT_2_Donut",
            "file_name": "DIE_01_GOOD.log",
            "wafer_x": "8",
            "wafer_y": "9",
            "die_row": "5",
            "die_col": "6",
        },
    ]
    report = uniqueness_report(rows)
    assert report["header_die_label_alone"]["unique"] is False
    assert report["filename_die_alone"]["unique"] is False
    assert report["header_lot_plus_die_label"]["unique"] is True
    assert report["parent_plus_filename"]["unique"] is True


def test_supplied_logs_are_inspectable_and_match_discovery() -> None:
    if not DISCOVERY_JSON.exists():
        pytest.fail("reports/data_discovery.json is missing; run scripts/run_data_discovery.py")
    payload = json.loads(DISCOVERY_JSON.read_text(encoding="utf-8"))
    per_log = payload["per_log"]
    assert per_log, "discovery JSON has no per-log measurements"
    pattern_counts = {row["pattern_count"] for row in per_log}
    vector_counts = {(row["vector_count_min"], row["vector_count_max"]) for row in per_log}
    records_per_vector = {
        (row["records_per_vector_min"], row["records_per_vector_max"]) for row in per_log
    }
    compare_counts = {row["compare_count"] for row in per_log}
    assert payload["pattern_structure"]["patterns_per_log_values"] == sorted(pattern_counts)
    assert all(row["issue_count"] == 0 for row in per_log)
    assert all(row["duplicate_slots"] == 0 for row in per_log)
    assert payload["state_values"]["x_token_count"] == 0
    assert payload["failure_semantics"]["status_matches_expected_versus_received_on_every_compare"] is True
    assert payload["identity"]["wafer_id_field_present"] is False
    assert "parent_plus_filename" in payload["identity"]["unique_keys"]
    assert payload["labels"]["use_as_ml_target"] is False

    dataset_root = raw_dataset_root(ROOT)
    for row in per_log:
        path = _log_under_configured_root(row, dataset_root)
        assert path.is_file(), path
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            first = handle.readline()
        assert first.startswith("=")

    good = next(row for row in per_log if row["file_name"].endswith("_GOOD.log"))
    fail = next(
        row
        for row in per_log
        if row["file_name"].endswith("_FAIL.log") and row["parent_name"] != good["parent_name"]
    )
    for row in (good, fail):
        scanned = scan_log(_log_under_configured_root(row, dataset_root))
        assert scanned["issue_count"] == 0
        assert scanned["pattern_count"] == row["pattern_count"]
        assert scanned["vector_ids"] == row["vector_ids"]
        assert scanned["compare_count"] == row["compare_count"]
        assert scanned["records_per_vector_unique"] == [
            row["records_per_vector_min"]
        ] or scanned["records_per_vector_min"] == row["records_per_vector_min"]
        assert scanned["state_tokens"].keys() <= {"H", "L"}
        assert set(scanned["status_tokens"]) <= {"PASS", "FAIL"}
        assert scanned["pass_and_mismatch"] == 0
        assert scanned["fail_and_equal"] == 0
        assert scanned["md5"] == row["md5"]

    assert len(pattern_counts) == 1
    assert len(vector_counts) == 1
    assert len(records_per_vector) == 1
    assert len(compare_counts) == 1
    assert payload["split_candidates"]["not_finalized"] is True
