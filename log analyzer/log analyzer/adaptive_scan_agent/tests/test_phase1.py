"""Validation, aggregation, and inventory tests."""

from pathlib import Path

from analysis.die_analyzer import summarize_die
from analysis.lot_analyzer import summarize_dataset, summarize_lot
from analysis.pattern_analyzer import PATTERN_COLUMNS
from analysis.phase1 import run_phase1
from ingestion.dataset_loader import discover_logs
from ingestion.scan import scan_log_text
from ingestion.validators import expected_cycle
from utils.config import load_dataset_config
from utils.errors import PhaseNotImplemented

from log_factory import canonical_records, mini_contract, render_log, render_record


def _scan(text, contract, die_id="DIE_01_GOOD", die_type="GOOD", lot_id="LOT_1_Center"):
    return scan_log_text(
        text,
        lot_id=lot_id,
        die_id=die_id,
        die_type=die_type,
        contract=contract,
    )


def test_valid_log_has_no_issues_and_exact_counts():
    contract = mini_contract()
    result = _scan(render_log(contract, canonical_records(contract)), contract)
    assert result.ok
    assert result.records_accepted == 12
    assert len(result.pattern_rows) == 2
    assert all(row.total_records == 6 for row in result.pattern_rows)
    assert all(row.pattern_failed == 0 for row in result.pattern_rows)
    assert {row.pattern_id for row in result.pattern_rows} == {1, 2}


def test_duplicate_record_is_reported():
    contract = mini_contract()
    records = canonical_records(contract)
    text = render_log(contract, records)
    duplicated = render_record(records[0])
    text = text.replace(duplicated, duplicated + "\n" + duplicated, 1)
    result = _scan(text, contract)
    assert any(issue.code == "DUPLICATE_RECORD" for issue in result.issues)
    assert result.records_accepted == contract.records_per_log


def test_missing_record_is_reported():
    contract = mini_contract()
    records = canonical_records(contract)
    kept = [record for record in records if record["cycle"] != 2]
    result = _scan(render_log(contract, kept), contract)
    codes = {issue.code for issue in result.issues}
    assert "MISSING_RECORD" in codes
    assert "CYCLE_SEQUENCE" in codes
    assert result.pattern_rows[0].total_records == contract.records_per_pattern - 1


def test_overlapping_cycle_is_reported():
    contract = mini_contract()
    records = canonical_records(contract)
    # Cycle 4 belongs to pattern 1 vector 2. Declare it as vector 1.
    records[3]["vector_id"] = 1
    result = _scan(render_log(contract, records), contract)
    assert any(issue.code == "OVERLAP_RECORD" for issue in result.issues)


def test_x_and_ignore_fail_validation():
    contract = mini_contract()
    records = canonical_records(contract)
    text = render_log(contract, records)
    text = text.replace("ExpectedStateChar[H]", "ExpectedStateChar[X]", 1)
    text = text.replace("Status[PASS]", "Status[IGNORE]", 1)
    result = _scan(text, contract)
    codes = {issue.code for issue in result.issues}
    assert "ILLEGAL_STATE" in codes
    assert "ILLEGAL_STATUS" in codes


def test_pass_fail_must_match_state_comparison():
    contract = mini_contract()
    records = canonical_records(contract)
    records[0]["status"] = "FAIL"
    result = _scan(render_log(contract, records), contract)
    assert any(issue.code == "STATUS_STATE_MISMATCH" for issue in result.issues)


def test_pattern_aggregation_counts_mismatches():
    contract = mini_contract()
    failures = {(2, 1, expected_cycle(2, 1, 1, contract))}
    records = canonical_records(contract, failures)
    # Add a second, LH mismatch on pattern 2.
    lh_cycle = expected_cycle(2, 1, 2, contract)
    for record in records:
        if record["cycle"] == lh_cycle:
            record["expected"] = "L"
            record["received"] = "H"
            record["status"] = "FAIL"
    result = _scan(render_log(contract, records), contract, die_id="DIE_04_FAIL", die_type="FAIL")
    pattern_2 = result.pattern_rows[1]
    assert pattern_2.pattern_failed == 1
    assert pattern_2.fail_records == 2
    assert pattern_2.pass_records == 4
    assert pattern_2.hl_mismatch_count == 1
    assert pattern_2.lh_mismatch_count == 1
    assert pattern_2.failing_vector_ids == (1,)
    assert pattern_2.first_failure_cycle == expected_cycle(2, 1, 1, contract)
    assert pattern_2.last_failure_cycle == lh_cycle
    assert pattern_2.failure_rate == 2 / 6
    assert result.pattern_rows[0].pattern_failed == 0


def test_die_aggregation():
    contract = mini_contract()
    failures = {(1, 1, expected_cycle(1, 1, 1, contract))}
    result = _scan(
        render_log(
            contract,
            canonical_records(contract, failures),
            die_id="DIE_04_FAIL",
        ),
        contract,
        die_id="DIE_04_FAIL",
        die_type="FAIL",
    )
    summary = summarize_die(result.pattern_rows, fail_records_by_vector=result.vector_fail_records)
    assert summary.total_patterns == 2
    assert summary.failing_pattern_count == 1
    assert summary.non_failing_pattern_count == 1
    assert summary.failing_pattern_ids == (1,)
    assert summary.total_fail_records == 1
    assert summary.fail_records_by_vector == {1: 1}


def test_lot_aggregation_repeated_and_unique_patterns():
    contract = mini_contract()
    shared = {(1, 1, expected_cycle(1, 1, 1, contract))}
    only_die_2 = {(2, 2, expected_cycle(2, 2, 3, contract))}
    rows = []
    for die_id, die_type, failures in (
        ("DIE_04_FAIL", "FAIL", shared),
        ("DIE_05_FAIL", "FAIL", shared | only_die_2),
    ):
        result = _scan(
            render_log(contract, canonical_records(contract, failures), die_id=die_id),
            contract,
            die_id=die_id,
            die_type=die_type,
        )
        rows.extend(result.pattern_rows)
    lot = summarize_lot("LOT_1_Center", rows)
    assert lot.total_dies == 2
    assert lot.fail_dies == 2
    assert lot.pattern_failure_counts[1] == 2
    assert lot.repeated_pattern_ids == (1,)
    assert lot.fail_class_repeated_pattern_ids == (1,)
    assert lot.patterns_unique_within_lot["DIE_05_FAIL"] == (2,)
    assert lot.fail_class_patterns_unique_within_lot["DIE_05_FAIL"] == (2,)
    dataset = summarize_dataset(rows)
    assert 1 in dataset.patterns_failing_in_multiple_lots or dataset.lot_count_by_pattern[1] == 1
    assert any(item[0] == 2 for item in dataset.patterns_unique_to_one_die)


def test_dataset_inventory_ignores_json_sidecars(tmp_path: Path):
    lot = tmp_path / "LOT_1_Center"
    lot.mkdir()
    (tmp_path / "ground_truth.json").write_text('{"do_not_use": true}', encoding="utf-8")
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    contract = mini_contract()
    log_path = lot / "DIE_01_GOOD.log"
    log_path.write_text(render_log(contract, canonical_records(contract)), encoding="utf-8")
    before = log_path.read_bytes()
    refs, issues = discover_logs(tmp_path)
    assert issues == []
    assert len(refs) == 1
    assert refs[0].die_type == "GOOD"
    assert log_path.read_bytes() == before


def test_real_dataset_inventory_and_cycle_formula():
    contract, raw_root = load_dataset_config()
    refs, issues = discover_logs(raw_root)
    assert issues == []
    assert len({ref.lot_id for ref in refs}) == 9
    assert len(refs) == 54
    assert sum(ref.die_type == "GOOD" for ref in refs) == 27
    assert sum(ref.die_type == "FAIL" for ref in refs) == 27
    assert expected_cycle(1, 1, 1, contract) == 1
    assert expected_cycle(1, 23, 234, contract) == 5382
    assert expected_cycle(2, 1, 1, contract) == 2000017
    assert expected_cycle(4, 3, 1, contract) == 6000517
    assert expected_cycle(200, 23, 234, contract) == 398008566


def test_pattern_table_columns_are_observations_only():
    assert "pattern_failed" in PATTERN_COLUMNS
    assert "historical_fail_rate" not in PATTERN_COLUMNS
    assert "predicted_failure_probability" not in PATTERN_COLUMNS


def test_later_phases_are_not_implemented():
    from ml.train import train_baseline
    from recommendation.adaptive_engine import AdaptiveEngine

    with pytest_raises():
        train_baseline()
    with pytest_raises():
        AdaptiveEngine().update_and_rerank(None, None, None, [])


def pytest_raises():
    import pytest

    return pytest.raises(PhaseNotImplemented)


def test_integration_parser_validator_pattern_aggregation(tmp_path: Path):
    contract = mini_contract()
    lot = tmp_path / "LOT_9_Scratch"
    lot.mkdir()
    failures = {(2, 1, expected_cycle(2, 1, 1, contract))}
    (lot / "DIE_01_GOOD.log").write_text(
        render_log(
            contract,
            canonical_records(contract),
            lot_id="LOT_9_Scratch",
            die_id="DIE_01_GOOD",
        ),
        encoding="utf-8",
    )
    (lot / "DIE_04_FAIL.log").write_text(
        render_log(
            contract,
            canonical_records(contract, failures),
            lot_id="LOT_9_Scratch",
            die_id="DIE_04_FAIL",
        ),
        encoding="utf-8",
    )
    result = run_phase1(tmp_path, contract)
    assert result.ok
    assert len(result.pattern_rows) == 4
    fail_rows = [row for row in result.pattern_rows if row.die_id == "DIE_04_FAIL"]
    assert [row.pattern_failed for row in fail_rows] == [0, 1]
    good_rows = [row for row in result.pattern_rows if row.die_type == "GOOD"]
    assert all(row.pattern_failed == 0 for row in good_rows)
    assert result.die_summaries[1].failing_pattern_count in {0, 1}
