"""Dataset inventory built only from files on disk and from scan_log measurements."""

from __future__ import annotations

import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from discovery.scan_log import scan_log


def discover_dataset(root: Path | None = None, workers: int = 1) -> dict:
    """Scan every raw log under data/raw and return measured structure.

    Sidecars are described and cross-checked after the scan. They are not
    used to fill in counts.
    """
    project = root or project_root()
    raw_root = locate_raw_tree(project)
    listing = list_dataset_files(raw_root)
    log_paths = [str(path) for path in listing["logs"]]
    if workers <= 1 or len(log_paths) <= 1:
        scans = [scan_log(path) for path in log_paths]
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            scans = list(pool.map(scan_log, log_paths, chunksize=1))
    scans.sort(key=lambda item: (item["parent_name"], item["file_name"]))
    aggregated = aggregate_scans(scans, listing)
    aggregated["sidecars"] = sidecar_summaries(listing["sidecars"])
    aggregated["cross_checks"] = cross_check_derived(project, scans)
    aggregated["report"] = build_report_document(aggregated, scans)
    return aggregated


def build_report_document(aggregated: dict, scans: list[dict]) -> dict:
    """Assemble the machine-readable discovery document from measurements."""
    per_log = aggregated["per_log"]
    labels = Counter(row["filename_label"] for row in aggregated["identities"])
    parents = sorted({row["parent_name"] for row in aggregated["identities"]})
    header_patterns = sorted({row["header_total_patterns"] for row in aggregated["identities"]})
    header_chains = sorted({row["header_scan_chains"] for row in aggregated["identities"]})
    header_shift = sorted({row["header_shift_cycles"] for row in aggregated["identities"]})
    header_capture = sorted({row["header_capture_cycles"] for row in aggregated["identities"]})
    wafer_id_present = any(row["has_wafer_id_field"] for row in aggregated["identities"])
    failing_by_label: dict[str, list[int]] = {}
    for row in aggregated["identities"]:
        failing_by_label.setdefault(str(row["filename_label"]), []).append(
            row["failing_patterns_by_status"]
        )
    label_failure_summary = {
        label: {
            "logs": len(values),
            "patterns_with_fail_status_min": min(values) if values else None,
            "patterns_with_fail_status_max": max(values) if values else None,
            "patterns_with_fail_status_unique": sorted(set(values)),
        }
        for label, values in sorted(failing_by_label.items())
    }
    example = next((scan for scan in scans if scan["first_fail_record"]), scans[0] if scans else None)
    good_example = next(
        (scan for scan in scans if "_GOOD" in scan["file_name"] and scan["first_fail_record"]),
        None,
    )
    fail_example = next(
        (scan for scan in scans if "_FAIL" in scan["file_name"] and scan["first_fail_record"]),
        None,
    )
    total_compares = sum(scan["compare_count"] for scan in scans)
    agreement = aggregated["status_agreement"]
    compare_rule_consistent = (
        agreement["pass_and_mismatch"] == 0
        and agreement["fail_and_equal"] == 0
        and agreement["other_status"] == 0
    )
    identity = aggregated["identity_uniqueness"]
    unique_keys = [name for name, body in identity.items() if body["unique"]]
    return {
        "dataset": {
            "raw_root": aggregated["file_listing"]["raw_root"],
            "resolved_root": aggregated["file_listing"]["resolved_root"],
            "log_count": aggregated["file_listing"]["log_count"],
            "directory_count": aggregated["file_listing"]["directory_count"],
            "lot_directories": parents,
            "lot_count": len(parents),
            "logs_per_directory": _logs_per_parent(per_log),
            "filename_labels": dict(labels),
            "total_compare_records": total_compares,
            "evidence": "directly_observed",
        },
        "log_structure": {
            "header_keys": aggregated["header_keys"],
            "header_total_patterns_values": header_patterns,
            "header_scan_chains_values": header_chains,
            "header_shift_cycles_values": header_shift,
            "header_capture_cycles_values": header_capture,
            "sites": aggregated["sites"],
            "footer_values": [list(item) for item in sorted({tuple(scan["footer_lines"]) for scan in scans})],
            "example_first_record": example["first_record"] if example else None,
            "example_good_labelled_fail_compare": (
                good_example["first_fail_record"] if good_example else None
            ),
            "example_fail_labelled_fail_compare": (
                fail_example["first_fail_record"] if fail_example else None
            ),
            "logs_with_parse_issues": len(aggregated["logs_with_structural_issues"]),
            "evidence": "directly_observed",
        },
        "pattern_structure": {
            "patterns_per_log_values": aggregated["pattern_counts"],
            "pattern_ids_contiguous_on_every_log": all(
                scan["pattern_ids_contiguous"] for scan in scans
            ),
            "pattern_order_increasing_on_every_log": all(
                scan["pattern_order_is_increasing_ids"] for scan in scans
            ),
            "logs_with_missing_pattern_ids": sum(1 for scan in scans if scan["missing_pattern_ids"]),
            "logs_with_interleaved_patterns": sum(
                1 for scan in scans if scan["interleaved_pattern_ids"]
            ),
            "logs_with_nonstandard_pattern_names": sum(
                scan["nonstandard_pattern_name_count"] for scan in scans
            ),
            "evidence": "directly_observed",
        },
        "vector_structure": {
            "vector_id_sets": aggregated["vector_id_sets"],
            "vectors_per_pattern_min_values": aggregated["vector_count_min_values"],
            "vectors_per_pattern_max_values": aggregated["vector_count_max_values"],
            "logs_with_vector_id_gaps": sum(1 for scan in scans if scan["vector_id_gaps"]),
            "field_name_in_compare_line": "Vector",
            "header_field_with_same_cardinality_name": "SCAN_CHAINS",
            "physical_scan_chain_meaning": (
                "not established from the compare record; "
                "header SCAN_CHAINS is a separate metadata field"
            ),
            "evidence": "directly_observed",
        },
        "compare_structure": {
            "records_per_vector": aggregated["records_per_vector"],
            "records_per_pattern": aggregated["records_per_pattern"],
            "records_per_log": aggregated["compare_counts_per_log"],
            "total_compare_records": total_compares,
            "pair_structure": (
                "one pattern/status/cycle/vector line followed by one "
                "ExpectedStateChar/ReceivedStateChar line"
            ),
            "evidence": "directly_observed",
        },
        "cycle_structure": {
            "observed_strides_between_consecutive_pattern_ids": aggregated["cycle_strides"],
            "stable_single_stride": len(aggregated["cycle_strides"]) == 1,
            "logs_with_noncontiguous_vectors": sum(
                scan["vectors_not_contiguous_count"] for scan in scans
            ),
            "logs_with_internal_vector_cycle_gaps": sum(
                1 for row in per_log if row["internal_vector_cycle_gap_patterns"]
            ),
            "duplicate_slots": sum(scan["duplicate_slots"] for scan in scans),
            "duplicate_cycle_events": sum(scan["duplicate_cycles"] for scan in scans),
            "cycles_unique_per_log": all(
                scan["unique_cycle_count"] == scan["compare_count"] for scan in scans
            ),
            "evidence": "derived_analytically_from_raw_logs",
        },
        "identity": {
            "wafer_id_field_present": wafer_id_present,
            "header_identity_fields": [
                "LOT_ID",
                "DIE_LABEL",
                "DIE_ROW",
                "DIE_COL",
                "WAFER_X",
                "WAFER_Y",
                "X1",
                "Y1",
                "X2",
                "Y2",
            ],
            "uniqueness": identity,
            "unique_keys": unique_keys,
            "evidence": "directly_observed",
        },
        "failure_semantics": {
            "compare_counts": agreement,
            "status_matches_expected_versus_received_on_every_compare": compare_rule_consistent,
            "compare_level_rule": (
                "Status[PASS] if and only if ExpectedStateChar equals ReceivedStateChar; "
                "Status[FAIL] if and only if they differ."
                if compare_rule_consistent
                else "Status and expected/received disagree on at least one compare. No single rule is forced."
            ),
            "pattern_level_rule": (
                "The log has no separate pattern-result line. "
                "A pattern contains a failure when at least one of its compare records has Status[FAIL]. "
                "On this dataset that is the same set of patterns as those with at least one expected/received mismatch."
                if compare_rule_consistent
                and all(
                    scan["failing_pattern_ids_by_status"] == scan["failing_pattern_ids_by_mismatch"]
                    for scan in scans
                )
                else "Pattern-level rollup is ambiguous because compare status and mismatches disagree."
            ),
            "patterns_with_fail_status_by_filename_label": label_failure_summary,
            "evidence": "derived_analytically_from_raw_logs",
        },
        "state_values": {
            "tokens": aggregated["state_tokens"],
            "x_token_count": aggregated["state_tokens"].get("X", 0)
            + aggregated["state_tokens"].get("x", 0),
            "evidence": "directly_observed",
        },
        "labels": {
            "filename_label_counts": dict(labels),
            "good_labelled_logs_with_fail_status": sum(
                1
                for row in aggregated["identities"]
                if row["filename_label"] == "GOOD" and row["failing_patterns_by_status"] > 0
            ),
            "fail_labelled_logs_with_fail_status": sum(
                1
                for row in aggregated["identities"]
                if row["filename_label"] == "FAIL" and row["failing_patterns_by_status"] > 0
            ),
            "fail_labelled_logs_without_fail_status": sum(
                1
                for row in aggregated["identities"]
                if row["filename_label"] == "FAIL" and row["failing_patterns_by_status"] == 0
            ),
            "filename_label_is": _filename_label_statement(aggregated["identities"]),
            "use_as_ml_target": False,
            "evidence": "directly_observed",
        },
        "sidecars": {
            "files": aggregated["sidecars"],
            "cross_checks": aggregated["cross_checks"],
        },
        "split_candidates": _split_candidates(identity, parents, wafer_id_present),
        "open_questions": _open_questions(wafer_id_present, compare_rule_consistent),
    }


def _filename_label_statement(identities: list[dict]) -> str:
    good_with_fail = sum(
        1
        for row in identities
        if row["filename_label"] == "GOOD" and row["failing_patterns_by_status"] > 0
    )
    good_total = sum(1 for row in identities if row["filename_label"] == "GOOD")
    die_labels = sorted({row["header_die_label"] for row in identities})
    return (
        "GOOD/FAIL filename label is a file-name class, not the compare result and not the ML target. "
        f"Header DIE_LABEL values observed: {die_labels}. "
        f"{good_with_fail} of {good_total} GOOD-labelled logs contain at least one Status[FAIL] compare."
    )


def _logs_per_parent(per_log: list[dict]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in per_log:
        counts[row["parent_name"]] = counts.get(row["parent_name"], 0) + 1
    return counts


def _split_candidates(identity: dict, parents: list[str], wafer_id_present: bool) -> dict:
    lot_available = len(parents) > 1 and identity["header_lot_plus_die_label"]["unique"]
    return {
        "available_grouping_fields": {
            "lot": "header LOT_ID and the parent directory name",
            "wafer": "no WAFER_ID field" if not wafer_id_present else "WAFER_ID",
            "die": "one log per file; header DIE_LABEL repeats across lots",
            "coordinates": "DIE_ROW, DIE_COL, WAFER_X, WAFER_Y, X1, Y1, X2, Y2",
        },
        "candidates": [
            {
                "name": "Leave-One-Lot-Out",
                "supported": lot_available,
                "reason": (
                    "Multiple lot directories and header LOT_ID values are present, "
                    "and lot plus die label distinguishes logs."
                    if lot_available
                    else "Lot grouping could not be shown."
                ),
            },
            {
                "name": "Leave-One-Wafer-Out",
                "supported": wafer_id_present,
                "reason": (
                    "A wafer id is present."
                    if wafer_id_present
                    else "No wafer id field exists, so a wafer holdout cannot be formed without inventing a wafer key."
                ),
            },
            {
                "name": "Leave-One-Die-Out",
                "supported": identity["parent_plus_filename"]["unique"],
                "reason": (
                    "Each log file is one die under a lot directory, and that path is unique."
                    if identity["parent_plus_filename"]["unique"]
                    else "Die paths are not unique."
                ),
            },
        ],
        "not_finalized": True,
        "evidence": "directly_observed_hierarchy_recommendation_only",
    }


def _open_questions(wafer_id_present: bool, compare_rule_consistent: bool) -> list[str]:
    questions = [
        "Whether the ML target should treat every Status[FAIL] compare as a positive pattern event, including FAIL compares inside GOOD-labelled logs, is not decided by the log. The filename label and the compare result are different facts.",
        "Vector is the field name in the compare line. Header SCAN_CHAINS has a numeric value. The log does not state that Vector N is physical scan chain N, and no pin or signal name is attached to the compare.",
        "Header CAPTURE_CYCLES is present, but compare records are not labeled as shift versus capture, so those cycles cannot be separated inside the body.",
        "START_TIME and END_TIME are header strings. Whether they are real tester timestamps or generated labels is not determined by the log text.",
    ]
    if not wafer_id_present:
        questions.append(
            "No WAFER_ID field is present. WAFER_X and WAFER_Y are coordinates, not a wafer identifier, until a grouping among those coordinates is demonstrated."
        )
    if not compare_rule_consistent:
        questions.append(
            "Status and expected/received disagree somewhere, so the compare failure rule is not settled."
        )
    questions.append(
        "The train/test split is not finalized. Leave-one-lot-out and leave-one-die-out are candidates; leave-one-wafer-out is not available from a wafer id."
    )
    return questions


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def locate_raw_tree(root: Path | None = None) -> Path:
    """Return the raw-data directory. Does not open log bodies."""
    from ml.dataset_paths import listing_blocked

    base = root or project_root()
    raw = base / "data" / "raw"
    blocked = listing_blocked(raw)
    if blocked is not None:
        raise FileNotFoundError(blocked)
    return raw


def list_dataset_files(raw_root: Path) -> dict:
    """Classify files under the raw tree without reading log bodies."""
    from ml.dataset_paths import iter_unfollowed, listing_blocked

    logs: list[Path] = []
    sidecars: list[Path] = []
    other: list[Path] = []
    directories: list[str] = []
    blocked = listing_blocked(raw_root)
    if blocked is not None:
        raise FileNotFoundError(blocked)
    for path in sorted(iter_unfollowed(raw_root)):
        if path.is_dir():
            directories.append(str(path.relative_to(raw_root)))
            continue
        if not path.is_file():
            other.append(path)
            continue
        if path.suffix.lower() == ".log":
            logs.append(path)
        elif path.suffix.lower() in {".json", ".yaml", ".yml", ".csv", ".md", ".txt"}:
            sidecars.append(path)
        else:
            other.append(path)
    return {
        "raw_root": str(raw_root),
        "resolved_root": str(raw_root.resolve()),
        "directories": directories,
        "logs": logs,
        "sidecars": sidecars,
        "other": other,
    }


def aggregate_scans(scans: list[dict], file_listing: dict) -> dict:
    """Roll scan measurements up to dataset-level observations."""
    pattern_counts = sorted({scan["pattern_count"] for scan in scans})
    vector_mins = sorted({scan["vector_count_min"] for scan in scans})
    vector_maxs = sorted({scan["vector_count_max"] for scan in scans})
    vector_id_sets = {tuple(scan["vector_ids"]) for scan in scans}
    records_per_vector = sorted(
        {value for scan in scans for value in scan["records_per_vector_unique"]}
    )
    records_per_pattern = sorted(
        {value for scan in scans for value in scan["records_per_pattern_unique"]}
    )
    compare_counts = sorted({scan["compare_count"] for scan in scans})
    strides = sorted(
        {
            value
            for scan in scans
            for value in scan["cycle_strides_between_consecutive_pattern_ids"]
        }
    )
    state_tokens: Counter[str] = Counter()
    status_tokens: Counter[str] = Counter()
    header_keys: set[str] = set()
    sites: Counter[str] = Counter()
    for scan in scans:
        state_tokens.update(scan["state_tokens"])
        status_tokens.update(scan["status_tokens"])
        header_keys.update(scan["header_keys"])
        sites.update(scan["sites"])

    identities = [_identity_row(scan) for scan in scans]
    disagreements = {
        "pass_and_mismatch": sum(scan["pass_and_mismatch"] for scan in scans),
        "fail_and_equal": sum(scan["fail_and_equal"] for scan in scans),
        "other_status": sum(scan["other_status"] for scan in scans),
        "pass_and_equal": sum(scan["pass_and_equal"] for scan in scans),
        "fail_and_mismatch": sum(scan["fail_and_mismatch"] for scan in scans),
    }
    structural_issues = [
        {
            "file_name": scan["file_name"],
            "parent_name": scan["parent_name"],
            "issue_count": scan["issue_count"],
            "issues": scan["issues"],
        }
        for scan in scans
        if scan["issue_count"] or scan["duplicate_slots"] or scan["nonstandard_pattern_name_count"]
    ]
    return {
        "file_listing": {
            "raw_root": file_listing["raw_root"],
            "resolved_root": file_listing["resolved_root"],
            "directory_count": len(file_listing["directories"]),
            "directories": file_listing["directories"],
            "log_count": len(file_listing["logs"]),
            "sidecar_names": [path.name for path in file_listing["sidecars"]],
            "other_names": [path.name for path in file_listing["other"]],
        },
        "pattern_counts": pattern_counts,
        "vector_count_min_values": vector_mins,
        "vector_count_max_values": vector_maxs,
        "vector_id_sets": [list(values) for values in sorted(vector_id_sets)],
        "records_per_vector": records_per_vector,
        "records_per_pattern": records_per_pattern,
        "compare_counts_per_log": compare_counts,
        "cycle_strides": strides,
        "state_tokens": dict(state_tokens),
        "status_tokens": dict(status_tokens),
        "sites": dict(sites),
        "header_keys": sorted(header_keys),
        "identities": identities,
        "identity_uniqueness": uniqueness_report(identities),
        "status_agreement": disagreements,
        "logs_with_structural_issues": structural_issues,
        "duplicate_files": _duplicate_files(scans),
        "per_log": [_compact_log(scan) for scan in scans],
    }


def _identity_row(scan: dict) -> dict:
    header = scan["header"]
    file_name = scan["file_name"]
    stem = Path(file_name).stem
    filename_label = None
    filename_die = None
    if "_GOOD" in stem or stem.endswith("_GOOD"):
        filename_label = "GOOD"
    if "_FAIL" in stem or stem.endswith("_FAIL"):
        filename_label = "FAIL" if filename_label is None else filename_label
    parts = stem.split("_")
    if len(parts) >= 2 and parts[0] == "DIE" and parts[1].isdigit():
        filename_die = f"DIE_{parts[1]}"
    return {
        "path": scan["path"],
        "parent_name": scan["parent_name"],
        "file_name": file_name,
        "filename_stem": stem,
        "filename_die": filename_die,
        "filename_label": filename_label,
        "header_lot_id": header.get("LOT_ID"),
        "header_die_label": header.get("DIE_LABEL"),
        "header_defect_type": header.get("DEFECT_TYPE"),
        "die_row": header.get("DIE_ROW"),
        "die_col": header.get("DIE_COL"),
        "wafer_x": header.get("WAFER_X"),
        "wafer_y": header.get("WAFER_Y"),
        "x1": header.get("X1"),
        "y1": header.get("Y1"),
        "x2": header.get("X2"),
        "y2": header.get("Y2"),
        "tester_name": header.get("TESTER_NAME"),
        "test_program": header.get("TEST_PROGRAM"),
        "device_name": header.get("DEVICE_NAME"),
        "start_time": header.get("START_TIME"),
        "end_time": header.get("END_TIME"),
        "header_total_patterns": header.get("TOTAL_PATTERNS"),
        "header_scan_chains": header.get("SCAN_CHAINS"),
        "header_shift_cycles": header.get("SHIFT_CYCLES"),
        "header_capture_cycles": header.get("CAPTURE_CYCLES"),
        "has_wafer_id_field": "WAFER_ID" in header,
        "failing_patterns_by_status": len(scan["failing_pattern_ids_by_status"]),
        "failing_pattern_ids_by_status": scan["failing_pattern_ids_by_status"],
        "fail_and_mismatch": scan["fail_and_mismatch"],
        "compare_count": scan["compare_count"],
    }


def uniqueness_report(rows: list[dict]) -> dict:
    """Test candidate identity keys. A key is unique when no two logs share it."""
    candidates = {
        "filename_die_alone": lambda row: row["filename_die"],
        "filename_stem_alone": lambda row: row["filename_stem"],
        "header_die_label_alone": lambda row: row["header_die_label"],
        "header_lot_plus_die_label": lambda row: (row["header_lot_id"], row["header_die_label"]),
        "parent_plus_filename": lambda row: (row["parent_name"], row["file_name"]),
        "header_lot_plus_filename_die": lambda row: (row["header_lot_id"], row["filename_die"]),
        "wafer_xy_alone": lambda row: (row["wafer_x"], row["wafer_y"]),
        "die_row_col_alone": lambda row: (row["die_row"], row["die_col"]),
        "header_lot_plus_row_col": lambda row: (
            row["header_lot_id"],
            row["die_row"],
            row["die_col"],
        ),
        "header_lot_plus_wafer_xy_plus_die_label": lambda row: (
            row["header_lot_id"],
            row["wafer_x"],
            row["wafer_y"],
            row["header_die_label"],
        ),
        "parent_plus_wafer_xy_plus_die_label": lambda row: (
            row["parent_name"],
            row["wafer_x"],
            row["wafer_y"],
            row["header_die_label"],
        ),
    }
    report = {}
    for name, key_fn in candidates.items():
        seen: dict[object, str] = {}
        duplicates: list[dict] = []
        missing = 0
        for row in rows:
            key = key_fn(row)
            if key is None or (isinstance(key, tuple) and any(part is None for part in key)):
                missing += 1
                continue
            owner = row["path"]
            if key in seen:
                duplicates.append({"key": list(key) if isinstance(key, tuple) else key, "paths": [seen[key], owner]})
            else:
                seen[key] = owner
        report[name] = {
            "unique": not duplicates and missing == 0 and len(seen) == len(rows),
            "distinct_keys": len(seen),
            "missing_key_count": missing,
            "duplicate_count": len(duplicates),
            "duplicate_examples": duplicates[:8],
        }
    return report


def _duplicate_files(scans: list[dict]) -> list[dict]:
    grouped: dict[str, list[str]] = {}
    for scan in scans:
        grouped.setdefault(scan["md5"], []).append(scan["path"])
    return [
        {"md5": digest, "paths": paths}
        for digest, paths in grouped.items()
        if len(paths) > 1
    ]


def _compact_log(scan: dict) -> dict:
    header = scan["header"]
    return {
        "path": scan["path"],
        "parent_name": scan["parent_name"],
        "file_name": scan["file_name"],
        "size_bytes": scan["size_bytes"],
        "md5": scan["md5"],
        "line_count": scan["line_count"],
        "compare_count": scan["compare_count"],
        "pattern_count": scan["pattern_count"],
        "pattern_id_first": scan["pattern_ids"][0] if scan["pattern_ids"] else None,
        "pattern_id_last": scan["pattern_ids"][-1] if scan["pattern_ids"] else None,
        "pattern_ids_contiguous": scan["pattern_ids_contiguous"],
        "missing_pattern_ids": scan["missing_pattern_ids"],
        "pattern_order_is_increasing_ids": scan["pattern_order_is_increasing_ids"],
        "interleaved_pattern_ids": scan["interleaved_pattern_ids"],
        "vector_ids": scan["vector_ids"],
        "vector_count_min": scan["vector_count_min"],
        "vector_count_max": scan["vector_count_max"],
        "vector_id_gaps": scan["vector_id_gaps"],
        "records_per_vector_min": scan["records_per_vector_min"],
        "records_per_vector_max": scan["records_per_vector_max"],
        "records_per_pattern_unique": scan["records_per_pattern_unique"],
        "cycle_strides": scan["cycle_strides_between_consecutive_pattern_ids"],
        "vectors_not_contiguous_count": scan["vectors_not_contiguous_count"],
        "duplicate_slots": scan["duplicate_slots"],
        "duplicate_cycles": scan["duplicate_cycles"],
        "unique_cycle_count": scan["unique_cycle_count"],
        "unique_slot_count": scan["unique_slot_count"],
        "issue_count": scan["issue_count"],
        "issues": scan["issues"],
        "footer_lines": scan["footer_lines"],
        "first_record": scan["first_record"],
        "first_fail_record": scan["first_fail_record"],
        "state_tokens": scan["state_tokens"],
        "status_tokens": scan["status_tokens"],
        "sites": scan["sites"],
        "pass_and_equal": scan["pass_and_equal"],
        "pass_and_mismatch": scan["pass_and_mismatch"],
        "fail_and_equal": scan["fail_and_equal"],
        "fail_and_mismatch": scan["fail_and_mismatch"],
        "other_status": scan["other_status"],
        "failing_pattern_count_by_status": len(scan["failing_pattern_ids_by_status"]),
        "failing_pattern_ids_by_status": scan["failing_pattern_ids_by_status"],
        "failing_pattern_count_by_mismatch": len(scan["failing_pattern_ids_by_mismatch"]),
        "status_fail_without_mismatch": scan["status_fail_without_mismatch"],
        "mismatch_without_status_fail": scan["mismatch_without_status_fail"],
        "header_lot_id": header.get("LOT_ID"),
        "header_die_label": header.get("DIE_LABEL"),
        "header_total_patterns": header.get("TOTAL_PATTERNS"),
        "header_scan_chains": header.get("SCAN_CHAINS"),
        "header_shift_cycles": header.get("SHIFT_CYCLES"),
        "header_capture_cycles": header.get("CAPTURE_CYCLES"),
        "nonstandard_pattern_name_count": scan["nonstandard_pattern_name_count"],
        "internal_vector_cycle_gap_patterns": [
            row["pattern_id"]
            for row in scan["pattern_spans"]
            if row["internal_vector_cycle_gap"]
        ],
    }


def sidecar_summaries(paths: list[Path]) -> list[dict]:
    """Describe sidecar JSON at the key level. Does not treat values as log facts."""
    summaries = []
    for path in paths:
        item = {
            "name": path.name,
            "path": str(path),
            "size_bytes": path.stat().st_size,
            "suffix": path.suffix.lower(),
        }
        if path.suffix.lower() == ".json":
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                item["parse_error"] = str(exc)
                summaries.append(item)
                continue
            item["top_type"] = type(payload).__name__
            if isinstance(payload, dict):
                item["top_level_keys"] = list(payload.keys())
            elif isinstance(payload, list):
                item["list_length"] = len(payload)
        summaries.append(item)
    return summaries


def cross_check_derived(root: Path, scans: list[dict]) -> dict:
    """Compare prior derived tables to this scan. Derived files are not evidence."""
    checks: dict[str, object] = {"derived_files_present": [], "notes": []}
    processed = root / "data" / "processed" / "pattern_level.csv"
    if processed.exists():
        checks["derived_files_present"].append(str(processed))
        checks["pattern_level_csv"] = _compare_pattern_csv(processed, scans)
    else:
        checks["pattern_level_csv"] = {"present": False}
    from ml.dataset_paths import resolve_ground_truth

    truth = resolve_ground_truth(root)
    try:
        truth.read_text(encoding="utf-8")
    except OSError:
        truth = None
    else:
        checks["derived_files_present"].append(str(truth))
        checks["ground_truth_json"] = _compare_ground_truth(Path(truth), scans)
    checks["notes"].append(
        "Sidecar and processed files were compared after the raw-log scan. "
        "Disagreement would be reported. Agreement does not make the sidecar the source of truth."
    )
    return checks


def _compare_pattern_csv(path: Path, scans: list[dict]) -> dict:
    import csv

    grouped: dict[tuple[str, str], dict] = {}
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = reader.fieldnames or []
        for row in reader:
            key = (row.get("lot_id", ""), row.get("die_id", ""))
            bucket = grouped.setdefault(
                key, {"rows": 0, "pattern_failed": 0, "fail_records": 0}
            )
            bucket["rows"] += 1
            bucket["pattern_failed"] += int(row.get("pattern_failed") or 0)
            bucket["fail_records"] += int(row.get("fail_records") or 0)
    scan_index = {}
    for scan in scans:
        stem = Path(scan["file_name"]).stem
        scan_index[(scan["parent_name"], stem)] = scan
    mismatches = []
    for key, bucket in sorted(grouped.items()):
        scan = scan_index.get(key)
        if scan is None:
            mismatches.append({"key": list(key), "reason": "csv key not found in scanned logs"})
            continue
        observed = len(scan["failing_pattern_ids_by_status"])
        if bucket["rows"] != scan["pattern_count"] or bucket["pattern_failed"] != observed:
            mismatches.append(
                {
                    "key": list(key),
                    "csv_rows": bucket["rows"],
                    "scanned_patterns": scan["pattern_count"],
                    "csv_pattern_failed": bucket["pattern_failed"],
                    "scanned_patterns_with_fail_status": observed,
                }
            )
    missing_in_csv = [list(key) for key in scan_index if key not in grouped]
    return {
        "present": True,
        "columns": columns,
        "row_count": sum(bucket["rows"] for bucket in grouped.values()),
        "group_count": len(grouped),
        "mismatch_count": len(mismatches),
        "mismatch_examples": mismatches[:12],
        "scanned_logs_missing_from_csv": missing_in_csv[:12],
        "evidence_role": "derived_cross_check",
    }


def _compare_ground_truth(path: Path, scans: list[dict]) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    mismatches = []
    compared = 0
    dies_without_failed_patterns = 0
    if not isinstance(payload, dict):
        return {"present": True, "error": "ground_truth.json is not an object"}
    scan_index = {(scan["parent_name"], Path(scan["file_name"]).stem): scan for scan in scans}
    for lot_name, dies in payload.items():
        if not isinstance(dies, dict):
            continue
        for die_key, body in dies.items():
            if not isinstance(body, dict):
                continue
            quality = body.get("quality")
            listed = body.get("failed_patterns")
            candidates = [
                key for key in scan_index if key[0] == lot_name and key[1].startswith(die_key + "_")
            ]
            if len(candidates) != 1:
                mismatches.append(
                    {
                        "lot": lot_name,
                        "die": die_key,
                        "reason": f"matched {len(candidates)} logs",
                    }
                )
                continue
            scan = scan_index[candidates[0]]
            compared += 1
            observed = scan["failing_pattern_ids_by_status"]
            if listed is None:
                dies_without_failed_patterns += 1
                continue
            if list(listed) != observed:
                mismatches.append(
                    {
                        "lot": lot_name,
                        "die": die_key,
                        "sidecar_failed_patterns": len(listed),
                        "log_patterns_with_fail_status": len(observed),
                        "only_in_sidecar": sorted(set(listed) - set(observed))[:20],
                        "only_in_log": sorted(set(observed) - set(listed))[:20],
                    }
                )
            filename_label = "FAIL" if "_FAIL" in Path(scan["file_name"]).stem else (
                "GOOD" if "_GOOD" in Path(scan["file_name"]).stem else None
            )
            if quality != filename_label:
                mismatches.append(
                    {
                        "lot": lot_name,
                        "die": die_key,
                        "sidecar_quality": quality,
                        "filename_label": filename_label,
                    }
                )
    return {
        "present": True,
        "lots": len(payload),
        "compared_dies_with_a_single_log_match": compared,
        "dies_without_failed_patterns_list": dies_without_failed_patterns,
        "mismatch_count": len(mismatches),
        "mismatch_examples": mismatches[:12],
        "evidence_role": "sidecar_cross_check_not_source_of_truth",
    }


def _compare_manifest(path: Path, scans: list[dict]) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    claimed = {
        "number_of_lots": payload.get("number_of_lots"),
        "total_logs": payload.get("total_logs"),
        "patterns_per_die": payload.get("patterns_per_die"),
        "channel_count": payload.get("channel_count"),
        "bits_per_channel": payload.get("bits_per_channel"),
        "total_bits": payload.get("total_bits"),
    }
    observed_patterns = sorted({scan["pattern_count"] for scan in scans})
    observed_vectors = sorted({tuple(scan["vector_ids"]) for scan in scans})
    observed_compares = sorted({scan["compare_count"] for scan in scans})
    return {
        "present": True,
        "claimed": claimed,
        "observed_pattern_counts": observed_patterns,
        "observed_compare_counts": observed_compares,
        "observed_vector_id_set_count": len(observed_vectors),
        "generator_version": payload.get("generator_version"),
        "dataset_name": payload.get("dataset_name"),
        "evidence_role": "generator_manifest_not_source_of_truth",
    }


def _compare_generation_config(path: Path, scans: list[dict]) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    strides = sorted(
        {
            value
            for scan in scans
            for value in scan["cycle_strides_between_consecutive_pattern_ids"]
        }
    )
    return {
        "present": True,
        "claimed_cycle_stride": payload.get("cycle_stride"),
        "observed_cycle_strides": strides,
        "claimed_patterns_per_die": payload.get("patterns_per_die"),
        "claimed_channel_count": payload.get("channel_count"),
        "claimed_bits_per_channel": payload.get("bits_per_channel"),
        "claimed_signal_names": payload.get("signals"),
        "contains_failure_recipe": "source_fail_channels" in payload or "lot_fail_modes" in payload,
        "evidence_role": "generator_configuration_not_a_log_observation",
    }
