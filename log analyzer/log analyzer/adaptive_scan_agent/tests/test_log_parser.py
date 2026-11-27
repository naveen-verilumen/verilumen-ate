"""Parser tests."""

from ingestion.log_parser import (
    parse_log_text,
    parse_record_header_line,
    parse_state_line,
)
from ingestion.scan import scan_log_text

from log_factory import canonical_records, mini_contract, render_log, render_record


def test_record_header_and_state_parsing():
    header = parse_record_header_line(
        "Pattern name [patterns.pat_scan_17] Site[1] Status[FAIL] Cycle[2000017] Vector[3]",
        10,
    )
    state = parse_state_line("ExpectedStateChar[H] ReceivedStateChar[L]", 11)
    assert header is not None
    assert header.pattern_name == "patterns.pat_scan_17"
    assert header.status == "FAIL"
    assert header.cycle == 2000017
    assert header.vector_id == 3
    assert state is not None
    assert state.expected_state == "H"
    assert state.received_state == "L"


def test_whitespace_variations_are_accepted():
    header = parse_record_header_line(
        "Pattern   name   [patterns.pat_scan_1]   Site[ 1 ]   Status[ PASS ]   "
        "Cycle[ 1 ]   Vector[ 1 ]",
        1,
    )
    state = parse_state_line(
        "ExpectedStateChar[ H ]    ReceivedStateChar[ L ]",
        2,
    )
    assert header is not None
    assert header.site == 1
    assert header.status == "PASS"
    assert header.cycle == 1
    assert header.vector_id == 1
    assert state is not None
    assert (state.expected_state, state.received_state) == ("H", "L")


def test_illegal_state_is_extracted_and_not_rewritten():
    state = parse_state_line("ExpectedStateChar[X] ReceivedStateChar[L]", 4)
    assert state is not None
    assert state.expected_state == "X"
    assert state.received_state == "L"


def test_ignore_status_is_extracted_and_not_rewritten():
    header = parse_record_header_line(
        "Pattern name [patterns.pat_scan_1] Site[1] Status[IGNORE] Cycle[1] Vector[1]",
        1,
    )
    assert header is not None
    assert header.status == "IGNORE"


def test_malformed_pattern_line_is_reported():
    contract = mini_contract()
    text = render_log(contract, canonical_records(contract)).replace(
        "Pattern name [patterns.pat_scan_1] Site[1] Status[PASS] Cycle[1] Vector[1]",
        "Pattern name [broken",
        1,
    )
    _header, records, issues = parse_log_text(
        text,
        pattern_prefix=contract.pattern_prefix,
        footer_line=contract.footer_line,
    )
    assert any(issue.code == "MALFORMED_RECORD" for issue in issues)
    assert all(record.cycle != 1 or record.pattern_id != 1 for record in records)


def test_parser_and_scanner_see_the_same_valid_records():
    contract = mini_contract()
    text = render_log(contract, canonical_records(contract), loose_whitespace=True)
    _header, records, issues = parse_log_text(
        text,
        pattern_prefix=contract.pattern_prefix,
        footer_line=contract.footer_line,
    )
    scan = scan_log_text(
        text,
        lot_id="LOT_1_Center",
        die_id="DIE_01_GOOD",
        die_type="GOOD",
        contract=contract,
    )
    assert issues == []
    assert scan.ok
    assert len(records) == contract.records_per_log
    assert scan.records_accepted == len(records)
    assert render_record(canonical_records(contract)[0], loose_whitespace=True)
