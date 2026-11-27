"""Human and machine reports for Phase 1 validation."""

from __future__ import annotations

import json
from pathlib import Path

from analysis.phase1 import Phase1Result
from utils.errors import Issue


def write_reports(result: Phase1Result, report_dir: Path, outputs: dict[str, str]) -> tuple[Path, Path]:
    report_dir.mkdir(parents=True, exist_ok=True)
    payload = build_report(result, outputs)
    json_path = report_dir / "phase1_validation.json"
    md_path = report_dir / "phase1_validation.md"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(payload), encoding="utf-8")
    return json_path, md_path


def build_report(result: Phase1Result, outputs: dict[str, str]) -> dict[str, object]:
    contract = result.contract
    good = sum(1 for ref in result.refs if ref.die_type == "GOOD")
    fail = sum(1 for ref in result.refs if ref.die_type == "FAIL")
    total_records = sum(scan.records_accepted for scan in result.scans)
    log_issues = sum(scan.issue_count for scan in result.scans)
    fail_die_checks = []
    for summary in result.die_summaries:
        if summary.die_type != "FAIL":
            continue
        expected = contract.fail_die_failing_patterns
        fail_die_checks.append(
            {
                "lot_id": summary.lot_id,
                "die_id": summary.die_id,
                "failing_patterns": summary.failing_pattern_count,
                "non_failing_patterns": summary.non_failing_pattern_count,
                "expected_failing_patterns": expected,
                "pass": expected is not None and summary.failing_pattern_count == expected,
            }
        )
    good_failing = [
        {
            "lot_id": summary.lot_id,
            "die_id": summary.die_id,
            "failing_patterns": summary.failing_pattern_count,
            "fail_records": summary.total_fail_records,
        }
        for summary in result.die_summaries
        if summary.die_type == "GOOD"
    ]
    return {
        "phase": 1,
        "status": "pass" if result.ok else "fail",
        "dataset_root": str(result.raw_root),
        "ground_truth_json_used": False,
        "die_class_source": (
            "Filename suffix GOOD or FAIL. Failing-pattern counts are computed "
            "from compare records, not from ground_truth.json."
        ),
        "geometry": {
            "patterns_per_die": contract.patterns_per_die,
            "vectors_per_pattern": contract.vectors_per_pattern,
            "records_per_vector": contract.records_per_vector,
            "records_per_pattern": contract.records_per_pattern,
            "records_per_log": contract.records_per_log,
            "cycle_stride": contract.cycle_stride,
        },
        "inventory": {
            "lots": len({ref.lot_id for ref in result.refs}),
            "dies": len(result.refs),
            "good_dies": good,
            "fail_dies": fail,
            "lot_names": sorted({ref.lot_id for ref in result.refs}),
        },
        "totals": {
            "pattern_rows": len(result.pattern_rows),
            "records_accepted": total_records,
            "expected_pattern_rows": len(result.refs) * contract.patterns_per_die,
            "expected_records": len(result.refs) * contract.records_per_log,
        },
        "parser_validation": {
            "logs_scanned": len(result.scans),
            "logs_passed": sum(1 for scan in result.scans if scan.ok),
            "logs_failed": sum(1 for scan in result.scans if not scan.ok),
            "log_issue_count": log_issues,
            "dataset_issue_count": len(result.issues),
        },
        "fail_die_checks": fail_die_checks,
        "good_die_observed_failures": good_failing,
        "lots": [
            {
                "lot_id": summary.lot_id,
                "total_dies": summary.total_dies,
                "good_dies": summary.good_dies,
                "fail_dies": summary.fail_dies,
                "repeated_failing_pattern_count": len(summary.repeated_pattern_ids),
                "repeated_failing_pattern_ids": list(summary.repeated_pattern_ids),
                "fail_class_repeated_pattern_count": len(summary.fail_class_repeated_pattern_ids),
                "fail_class_repeated_pattern_ids": list(summary.fail_class_repeated_pattern_ids),
                "fail_class_patterns_unique_within_lot": {
                    die_id: list(pattern_ids)
                    for die_id, pattern_ids in summary.fail_class_patterns_unique_within_lot.items()
                },
                "dies_with_unique_patterns": {
                    die_id: list(pattern_ids)
                    for die_id, pattern_ids in summary.patterns_unique_within_lot.items()
                },
            }
            for summary in result.lot_summaries
        ],
        "dataset_pattern_stats": {
            "patterns_failing_in_multiple_lots": list(
                result.dataset_stats.patterns_failing_in_multiple_lots
            ),
            "patterns_unique_to_one_die_count": len(result.dataset_stats.patterns_unique_to_one_die),
            "patterns_unique_to_one_die": [
                {"pattern_id": pattern_id, "lot_id": lot_id, "die_id": die_id}
                for pattern_id, lot_id, die_id in result.dataset_stats.patterns_unique_to_one_die
            ],
            "fail_class_patterns_failing_in_multiple_lots": list(
                result.dataset_stats.fail_class_patterns_failing_in_multiple_lots
            ),
            "fail_class_patterns_unique_to_one_die_count": len(
                result.dataset_stats.fail_class_patterns_unique_to_one_die
            ),
            "fail_class_patterns_unique_to_one_die": [
                {"pattern_id": pattern_id, "lot_id": lot_id, "die_id": die_id}
                for pattern_id, lot_id, die_id in result.dataset_stats.fail_class_patterns_unique_to_one_die
            ],
        },
        "log_results": [
            {
                "path": scan.path,
                "lot_id": scan.lot_id,
                "die_id": scan.die_id,
                "die_type": scan.die_type,
                "records_accepted": scan.records_accepted,
                "issue_count": scan.issue_count,
                "issues": [issue.to_dict() for issue in scan.issues],
            }
            for scan in result.scans
        ],
        "dataset_issues": [issue.to_dict() for issue in result.issues],
        "outputs": outputs,
        "not_implemented": [
            "Phase 2 ML dataset and leakage-safe features",
            "Phase 3 model training and probability prediction",
            "Phase 4 pattern ranking",
            "Phase 5 adaptive current-die re-ranking",
            "Phase 6 simulation and policy comparison",
            "Phase 7 dashboard/API",
        ],
    }


def render_markdown(payload: dict[str, object]) -> str:
    inventory = payload["inventory"]
    geometry = payload["geometry"]
    totals = payload["totals"]
    validation = payload["parser_validation"]
    assert isinstance(inventory, dict)
    assert isinstance(geometry, dict)
    assert isinstance(totals, dict)
    assert isinstance(validation, dict)
    fail_checks = payload["fail_die_checks"]
    assert isinstance(fail_checks, list)
    fail_pass = sum(1 for item in fail_checks if item["pass"])
    lines = [
        "# Phase 1 validation",
        "",
        f"Status: **{payload['status']}**",
        "",
        "Phase 1 discovers the scan logs, parses every compare record, validates the geometry, and writes raw pattern observations. It does not train a model and does not recommend a scan order.",
        "",
        f"Dataset root: `{payload['dataset_root']}`",
        "",
        "Die class comes from the filename (`GOOD` or `FAIL`). Failing patterns are counted from compare records. `ground_truth.json` is not read.",
        "",
        "## Inventory",
        "",
        f"- Lots: {inventory['lots']}",
        f"- Dies: {inventory['dies']}",
        f"- GOOD dies: {inventory['good_dies']}",
        f"- FAIL dies: {inventory['fail_dies']}",
        "",
        "## Geometry",
        "",
        f"- Patterns per die: {geometry['patterns_per_die']}",
        f"- Vectors per pattern: {geometry['vectors_per_pattern']}",
        f"- Records per vector: {geometry['records_per_vector']}",
        f"- Records per pattern: {geometry['records_per_pattern']}",
        f"- Records per log: {geometry['records_per_log']}",
        f"- Cycle stride: {geometry['cycle_stride']}",
        "",
        "## Parser validation",
        "",
        f"- Logs scanned: {validation['logs_scanned']}",
        f"- Logs passed: {validation['logs_passed']}",
        f"- Logs failed: {validation['logs_failed']}",
        f"- Compare records accepted: {totals['records_accepted']}",
        f"- Pattern rows: {totals['pattern_rows']}",
        f"- FAIL dies with the expected failing-pattern count: {fail_pass} / {len(fail_checks)}",
        "",
        "`pattern_failed` is the observed raw result. It is not a predicted failure probability.",
        "",
        "## Observed failures",
        "",
    ]
    good_failures = payload.get("good_die_observed_failures", [])
    assert isinstance(good_failures, list)
    if good_failures:
        pattern_counts = [int(item["failing_patterns"]) for item in good_failures]
        record_counts = [int(item["fail_records"]) for item in good_failures]
        lines.append(
            f"- GOOD dies: {len(good_failures)} dies, "
            f"{min(pattern_counts)}–{max(pattern_counts)} patterns with at least one FAIL record, "
            f"{min(record_counts)}–{max(record_counts)} FAIL records per die. "
            "These are background mismatches. The die class remains GOOD."
        )
    lines.append(
        f"- FAIL dies with exactly the expected failing-pattern count: {fail_pass} / {len(fail_checks)}"
    )
    lines.extend(["", "## Lot summary", ""])
    lines.append(
        "Counts below that use every die include GOOD-die background mismatches. "
        "FAIL-die counts use only dies labeled FAIL."
    )
    lines.append("")
    lots = payload["lots"]
    assert isinstance(lots, list)
    for lot in lots:
        fail_class_count = lot.get(
            "fail_class_repeated_pattern_count",
            lot["repeated_failing_pattern_count"],
        )
        lines.append(
            f"- {lot['lot_id']}: {lot['total_dies']} dies "
            f"({lot['good_dies']} GOOD, {lot['fail_dies']} FAIL); "
            f"{fail_class_count} patterns fail on more than one FAIL die; "
            f"{lot['repeated_failing_pattern_count']} patterns fail on more than one die of either class"
        )
    stats = payload["dataset_pattern_stats"]
    assert isinstance(stats, dict)
    fail_class_multi = stats.get(
        "fail_class_patterns_failing_in_multiple_lots",
        stats["patterns_failing_in_multiple_lots"],
    )
    fail_class_unique = stats.get(
        "fail_class_patterns_unique_to_one_die_count",
        stats["patterns_unique_to_one_die_count"],
    )
    lines.extend(
        [
            "",
            "## Cross-lot pattern behavior",
            "",
            f"- Patterns failing on FAIL dies in more than one lot: {len(fail_class_multi)}",
            f"- Patterns whose FAIL-die failure is unique to one die: {fail_class_unique}",
            f"- Patterns failing in more than one lot, including GOOD-die background: {len(stats['patterns_failing_in_multiple_lots'])}",
            f"- Patterns whose observed failure, including background, is unique to one die: {stats['patterns_unique_to_one_die_count']}",
            "",
            "Lot frequencies in `lot_pattern_frequency.csv` describe the full sample. They are not features for a later model.",
            "",
            "## Outputs",
            "",
        ]
    )
    outputs = payload["outputs"]
    assert isinstance(outputs, dict)
    for name, path in outputs.items():
        lines.append(f"- {name}: `{path}`")
    dataset_issues = payload["dataset_issues"]
    assert isinstance(dataset_issues, list)
    if dataset_issues:
        lines.extend(["", "## Dataset issues", ""])
        for issue in dataset_issues:
            lines.append(f"- {issue['code']}: {issue['message']}")
    failed_logs = [
        log
        for log in payload["log_results"]
        if log["issue_count"]
    ]
    if failed_logs:
        lines.extend(["", "## Log issues", ""])
        for log in failed_logs:
            lines.append(f"### {log['lot_id']} / {log['die_id']}")
            lines.append("")
            for issue in log["issues"]:
                line_no = f" line {issue['line']}" if issue["line"] else ""
                lines.append(f"- {issue['code']}{line_no}: {issue['message']}")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def issue_codes(issues: list[Issue]) -> list[str]:
    return [issue.code for issue in issues]
