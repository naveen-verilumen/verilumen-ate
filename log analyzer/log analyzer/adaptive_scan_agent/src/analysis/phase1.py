"""Phase 1 pipeline: discover, parse, validate, and aggregate."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

from analysis.die_analyzer import DieSummary, summarize_die
from analysis.lot_analyzer import (
    DatasetPatternStats,
    LotSummary,
    frequency_rows,
    lot_csv_rows,
    summarize_dataset,
    summarize_lot,
)
from analysis.pattern_analyzer import PATTERN_COLUMNS, PatternRow
from ingestion.dataset_loader import DieLogRef, discover_logs
from ingestion.scan import LogScanResult, scan_log_file
from ingestion.validators import validate_fail_die, validate_inventory
from utils.config import DatasetContract
from utils.errors import Issue


@dataclass
class Phase1Result:
    contract: DatasetContract
    raw_root: Path
    refs: list[DieLogRef]
    scans: list[LogScanResult]
    pattern_rows: list[PatternRow]
    die_summaries: list[DieSummary]
    lot_summaries: list[LotSummary]
    dataset_stats: DatasetPatternStats
    issues: list[Issue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.issues and all(scan.ok for scan in self.scans)


def run_phase1(
    raw_root: Path,
    contract: DatasetContract,
    progress=None,
) -> Phase1Result:
    refs, discovery_issues = discover_logs(raw_root)
    issues = list(discovery_issues)
    issues.extend(validate_inventory(refs, contract))
    scans: list[LogScanResult] = []
    for index, ref in enumerate(refs, start=1):
        if progress is not None:
            progress(index, len(refs), ref)
        scans.append(scan_log_file(ref, contract))
    pattern_rows: list[PatternRow] = []
    die_summaries: list[DieSummary] = []
    for scan in scans:
        pattern_rows.extend(scan.pattern_rows)
        summary = summarize_die(
            scan.pattern_rows,
            fail_records_by_vector=scan.vector_fail_records,
        )
        die_summaries.append(summary)
        issues.extend(
            validate_fail_die(
                lot_id=summary.lot_id,
                die_id=summary.die_id,
                die_type=summary.die_type,
                failing_pattern_count=summary.failing_pattern_count,
                contract=contract,
            )
        )
    expected_rows = len(refs) * contract.patterns_per_die
    if len(pattern_rows) != expected_rows:
        issues.append(
            Issue(
                code="PATTERN_ROW_COUNT",
                message=f"Built {len(pattern_rows)} pattern rows; expected {expected_rows}",
            )
        )
    expected_records = len(refs) * contract.records_per_log
    accepted_records = sum(scan.records_accepted for scan in scans)
    if accepted_records != expected_records:
        issues.append(
            Issue(
                code="RECORD_COUNT",
                message=f"Accepted {accepted_records} compare records; expected {expected_records}",
            )
        )
    lot_ids = sorted({ref.lot_id for ref in refs})
    lot_summaries = [summarize_lot(lot_id, pattern_rows) for lot_id in lot_ids]
    dataset_stats = summarize_dataset(pattern_rows)
    return Phase1Result(
        contract=contract,
        raw_root=raw_root,
        refs=refs,
        scans=scans,
        pattern_rows=pattern_rows,
        die_summaries=die_summaries,
        lot_summaries=lot_summaries,
        dataset_stats=dataset_stats,
        issues=issues,
    )


def write_phase1_tables(result: Phase1Result, processed_dir: Path) -> dict[str, str]:
    processed_dir.mkdir(parents=True, exist_ok=True)
    pattern_path = processed_dir / "pattern_level.csv"
    die_path = processed_dir / "die_level.csv"
    die_json_path = processed_dir / "die_level.json"
    lot_path = processed_dir / "lot_level.csv"
    frequency_path = processed_dir / "lot_pattern_frequency.csv"
    roles_path = processed_dir / "column_roles.json"

    _write_csv(pattern_path, PATTERN_COLUMNS, [row.as_csv_row() for row in result.pattern_rows])
    die_columns = (
        "lot_id",
        "die_id",
        "die_type",
        "total_patterns",
        "failing_patterns",
        "non_failing_patterns",
        "total_pass_records",
        "total_fail_records",
        "compare_failure_rate",
        "failing_pattern_ids",
    )
    _write_csv(die_path, die_columns, [summary.as_csv_row() for summary in result.die_summaries])
    lot_columns = (
        "lot_id",
        "total_dies",
        "good_dies",
        "fail_dies",
        "repeated_failing_pattern_count",
        "repeated_failing_pattern_ids",
        "fail_class_repeated_pattern_count",
        "fail_class_repeated_pattern_ids",
    )
    _write_csv(lot_path, lot_columns, lot_csv_rows(result.lot_summaries))
    frequency = frequency_rows(result.pattern_rows)
    _write_csv(
        frequency_path,
        (
            "lot_id",
            "pattern_id",
            "die_count",
            "failing_die_count",
            "failing_fail_class_die_count",
            "descriptive_frequency",
            "statistic_role",
        ),
        frequency,
    )
    die_json_path.write_text(
        json.dumps([_die_payload(summary) for summary in result.die_summaries], indent=2),
        encoding="utf-8",
    )
    roles_path.write_text(json.dumps(_column_roles(), indent=2), encoding="utf-8")
    return {
        "pattern_level": str(pattern_path),
        "die_level": str(die_path),
        "die_level_json": str(die_json_path),
        "lot_level": str(lot_path),
        "lot_pattern_frequency": str(frequency_path),
        "column_roles": str(roles_path),
    }


def _write_csv(path: Path, columns: tuple[str, ...], rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _die_payload(summary: DieSummary) -> dict[str, object]:
    return {
        "lot_id": summary.lot_id,
        "die_id": summary.die_id,
        "die_type": summary.die_type,
        "total_patterns": summary.total_patterns,
        "failing_patterns": summary.failing_pattern_count,
        "non_failing_patterns": summary.non_failing_pattern_count,
        "total_pass_records": summary.total_pass_records,
        "total_fail_records": summary.total_fail_records,
        "compare_failure_rate": summary.compare_failure_rate,
        "failing_pattern_ids": list(summary.failing_pattern_ids),
        "failure_distribution": {str(k): v for k, v in summary.failure_distribution.items()},
        "patterns_failing_by_vector": {
            str(k): v for k, v in summary.patterns_failing_by_vector.items()
        },
        "fail_records_by_vector": {
            str(k): v for k, v in summary.fail_records_by_vector.items()
        },
    }


def _column_roles() -> dict[str, object]:
    return {
        "pattern_level.csv": {
            "identifiers": ["lot_id", "die_id", "die_type", "pattern_id"],
            "observed_raw_results": [
                "total_records",
                "pass_records",
                "fail_records",
                "failure_rate",
                "pattern_failed",
                "failing_vector_count",
                "failing_vector_ids",
                "first_failure_cycle",
                "last_failure_cycle",
                "HL_mismatch_count",
                "LH_mismatch_count",
            ],
            "features_available_before_execution": [],
            "current_die_observed_results": [],
            "leakage_rule": (
                "pattern_failed and the count, rate, vector, and cycle columns are "
                "observations after the pattern executed. They must not be used as "
                "features when predicting that same pattern on that same die. "
                "Historical features have to be computed later from other dies only."
            ),
        },
        "lot_pattern_frequency.csv": {
            "statistic_role": "descriptive_aggregate_not_a_model_feature",
            "leakage_rule": (
                "Frequencies are computed from the full observed sample, including "
                "the die that would later be predicted. Do not feed this table to "
                "the model as features."
            ),
        },
    }
