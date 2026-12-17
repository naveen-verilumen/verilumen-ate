"""Automated tests for M6 Historical Failure Analysis and Ranking."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from historical_ranker import HistoricalRanker, HistoricalRankerConfig


def _write_mock_exec(path: Path) -> None:
    payload = {
        "execution_mode": "PRODUCTION",
        "dies": [
            {
                "die_id": "DIE_001",
                "patterns": [
                    {"pattern_id": "pat_a", "stil_file": "STIL_001.stil", "execution_result": "FAIL"},
                    {"pattern_id": "pat_b", "stil_file": "STIL_002.stil", "execution_result": "UNKNOWN"},
                ],
            },
            {
                "die_id": "DIE_002",
                "patterns": [
                    {"pattern_id": "pat_a", "stil_file": "STIL_001.stil", "execution_result": "PASS"},
                    {"pattern_id": "pat_b", "stil_file": "STIL_002.stil", "execution_result": "PASS"},
                ],
            },
            {
                "die_id": "DIE_003",
                "patterns": [
                    {"pattern_id": "pat_a", "stil_file": "STIL_001.stil", "execution_result": "PASS"},
                    {"pattern_id": "pat_b", "stil_file": "STIL_002.stil", "execution_result": "FAIL"},
                ],
            },
        ],
    }
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_aggregation_smoothing_unknown_exclusion_and_tiebreak(tmp_path: Path) -> None:
    exec_path = tmp_path / "exec.json"
    _write_mock_exec(exec_path)

    ranker = HistoricalRanker(HistoricalRankerConfig(alpha=1.0, beta=1.0))
    report = ranker.rank_from_execution_results(exec_path)

    # pat_a: 3 executions (1 FAIL, 2 PASS) -> (1+1)/(3+2) = 0.4
    # pat_b: 2 executions (1 FAIL, 1 PASS, 1 UNKNOWN excluded) -> (1+1)/(2+2) = 0.5
    by_pat = {r.entity_id: r for r in report.pattern_rankings}
    assert by_pat["pat_b"].executions == 2
    assert by_pat["pat_b"].smoothed_failure_rate == 0.5
    assert by_pat["pat_b"].rank == 1

    assert by_pat["pat_a"].executions == 3
    assert by_pat["pat_a"].smoothed_failure_rate == 0.4
    assert by_pat["pat_a"].rank == 2


def test_leakage_prevention_max_dies(tmp_path: Path) -> None:
    exec_path = tmp_path / "exec.json"
    _write_mock_exec(exec_path)

    ranker = HistoricalRanker(HistoricalRankerConfig(alpha=1.0, beta=1.0))
    # Only DIE_001 visible: pat_b is UNKNOWN so it must not appear
    report = ranker.rank_from_execution_results(exec_path, max_dies=1)
    assert report.dies_included == 1
    assert [r.entity_id for r in report.pattern_rankings] == ["pat_a"]
