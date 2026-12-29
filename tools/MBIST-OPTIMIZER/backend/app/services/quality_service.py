import numpy as np
import pandas as pd

from app.core.config import SYNTHETIC_NOTICE
from app.data.checks import (
    column_gap,
    dies_missing_events,
    duplicate_die_memory,
    final_bin_matches_priority,
    march_cycle_formula_holds,
    march_time_formula_holds,
    repair_time_formula_holds,
    total_time_is_component_sum,
)
from app.data.loader import DatasetBundle
from app.data.schema import EXPECTED_COLUMNS, EXPECTED_ROWS
from app.schemas import QualityCheck, ValidationReport


def _check(
    check_id: str,
    name: str,
    status: str,
    actual: str,
    detail: str,
    expected: str | None = None,
) -> QualityCheck:
    return QualityCheck(
        id=check_id,
        name=name,
        status=status,  # type: ignore[arg-type]
        expected=expected,
        actual=actual,
        detail=detail,
    )


def _schema_checks(file_name: str, frame: pd.DataFrame) -> list[QualityCheck]:
    expected_rows = EXPECTED_ROWS[file_name]
    expected_cols = EXPECTED_COLUMNS[file_name]
    missing, unexpected = column_gap(frame, expected_cols)
    row_status = "pass" if len(frame) == expected_rows else "fail"
    col_status = "pass" if not missing and not unexpected else "fail"
    return [
        _check(
            f"{file_name}-rows",
            f"{file_name} row count",
            row_status,
            str(len(frame)),
            "Row count is computed from the file and compared with the discovery expectation.",
            expected=str(expected_rows),
        ),
        _check(
            f"{file_name}-columns",
            f"{file_name} columns",
            col_status,
            f"{len(frame.columns)} columns",
            _column_detail(missing, unexpected),
            expected=f"{len(expected_cols)} named columns",
        ),
        _check(
            f"{file_name}-nulls",
            f"{file_name} missing values",
            "pass" if int(frame.isna().sum().sum()) == 0 else "fail",
            str(int(frame.isna().sum().sum())),
            "Missing cells across the whole table.",
            expected="0",
        ),
        _check(
            f"{file_name}-dup-rows",
            f"{file_name} duplicate rows",
            "pass" if int(frame.duplicated().sum()) == 0 else "fail",
            str(int(frame.duplicated().sum())),
            "Fully duplicated records.",
            expected="0",
        ),
    ]


def _column_detail(missing: list[str], unexpected: list[str]) -> str:
    if not missing and not unexpected:
        return "Column names match the expected schema."
    parts = []
    if missing:
        parts.append("Missing: " + ", ".join(missing))
    if unexpected:
        parts.append("Unexpected: " + ", ".join(unexpected))
    return ". ".join(parts)


def build_validation(bundle: DatasetBundle) -> ValidationReport:
    memories, dies, events = bundle.memories, bundle.dies, bundle.events
    checks: list[QualityCheck] = []
    checks.extend(_schema_checks("memories.csv", memories))
    checks.extend(_schema_checks("die_results.csv", dies))
    checks.extend(_schema_checks("fail_events.csv", events))

    mem_dups = int(memories["mem_id"].duplicated().sum())
    die_dups = int(dies["die_id"].duplicated().sum())
    spatial_dups = int(dies.duplicated(["wafer_id", "die_x", "die_y"]).sum())
    checks.append(
        _check(
            "mem-id-unique",
            "mem_id uniqueness",
            "pass" if mem_dups == 0 else "fail",
            f"{memories['mem_id'].nunique()} unique, {mem_dups} duplicates",
            "mem_id is the memory primary key.",
            expected="0 duplicates",
        )
    )
    checks.append(
        _check(
            "die-id-unique",
            "die_id uniqueness",
            "pass" if die_dups == 0 else "fail",
            f"{dies['die_id'].nunique()} unique, {die_dups} duplicates",
            "die_id is the die primary key.",
            expected="0 duplicates",
        )
    )
    checks.append(
        _check(
            "die-spatial-key",
            "Wafer spatial key",
            "pass" if spatial_dups == 0 else "fail",
            f"{spatial_dups} duplicate (wafer_id, die_x, die_y) rows",
            "The physical die key is wafer plus coordinates. lot_id plus coordinates is not unique.",
            expected="0 duplicates",
        )
    )

    orphan_dies = int((~events["die_id"].isin(set(dies["die_id"]))).sum())
    orphan_mems = int((~events["mem_id"].isin(set(memories["mem_id"]))).sum())
    checks.append(
        _check(
            "fk-die",
            "fail_events.die_id foreign key",
            "pass" if orphan_dies == 0 else "fail",
            f"{orphan_dies} orphan rows",
            "Every fault event must reference a die.",
            expected="0 orphans",
        )
    )
    checks.append(
        _check(
            "fk-mem",
            "fail_events.mem_id foreign key",
            "pass" if orphan_mems == 0 else "fail",
            f"{orphan_mems} orphan rows",
            "Every fault event must reference a memory.",
            expected="0 orphans",
        )
    )

    joined = events.merge(
        memories[["mem_id", "mem_type", "bitcell"]],
        on="mem_id",
        how="left",
        suffixes=("", "_inventory"),
    )
    attr_mismatch = int(
        (
            (joined["mem_type"] != joined["mem_type_inventory"])
            | (joined["bitcell"] != joined["bitcell_inventory"])
        ).sum()
    )
    checks.append(
        _check(
            "event-attributes",
            "Event memory attributes",
            "pass" if attr_mismatch == 0 else "fail",
            f"{attr_mismatch} mismatched rows",
            "mem_type and bitcell on the event match the inventory.",
            expected="0 mismatches",
        )
    )

    repeated_keys, repeated_rows, key_labels = duplicate_die_memory(events)
    checks.append(
        _check(
            "event-die-memory",
            "Repeated die-memory event pairs",
            "warn" if repeated_keys else "pass",
            f"{repeated_keys} keys, {repeated_rows} rows",
            "These rows are kept. The event grain is a fault event, not a unique failing memory. "
            + ("; ".join(key_labels) if key_labels else "No repeated keys."),
            expected="0 repeated keys",
        )
    )

    march_ss_true = int(events["det_MarchSS"].sum())
    forced = march_ss_true == len(events) and len(events) > 0
    checks.append(
        _check(
            "march-ss-flag",
            "det_MarchSS coverage flag",
            "warn" if forced else "pass",
            f"{march_ss_true} of {len(events)} true",
            "When every row is true, this column cannot independently validate March SS coverage. "
            "The dataset generator forces the flag true.",
        )
    )

    raw_present = bool(events["fault_type"].astype(str).str.contains("RAW", case=False).any())
    checks.append(
        _check(
            "march-raw",
            "March RAW events",
            "pass" if raw_present else "warn",
            "present" if raw_present else "absent",
            "March RAW is named in the technical document. This check records whether fault_type contains it.",
        )
    )

    corr = float(dies["leakage_na"].corr(dies["iddq_ua"]))
    checks.append(
        _check(
            "leakage-iddq",
            "leakage_na and iddq_ua",
            "warn" if corr >= 0.9 else "pass",
            f"Pearson r = {corr:.4f}",
            "The columns use different unit suffixes (nA and µA) and move together. "
            "They are not treated as independent measurements.",
        )
    )

    ret_missing = dies_missing_events(dies, events, "retention_fail")
    vmin_missing = dies_missing_events(dies, events, "vmin_corner_only_fail")
    ret_total = int(dies["retention_fail"].sum())
    vmin_total = int(dies["vmin_corner_only_fail"].sum())
    checks.append(
        _check(
            "labels-without-events",
            "Failure labels without fault events",
            "warn" if ret_missing or vmin_missing else "pass",
            f"retention {ret_missing} of {ret_total}; vmin-corner {vmin_missing} of {vmin_total}",
            "A die-level retention or Vmin-corner flag does not always have a fail_events row.",
        )
    )

    early_over = int((dies["early_mats_fails"] > dies["march_failing_mems"]).sum())
    checks.append(
        _check(
            "early-mats-bound",
            "early_mats_fails bound",
            "pass" if early_over == 0 else "fail",
            f"{early_over} rows exceed march_failing_mems",
            "The short MATS+ count is a partial view of the March fail count.",
            expected="0",
        )
    )

    checks.append(
        _check(
            "cycle-formula",
            "March SS cycle formula",
            "pass" if march_cycle_formula_holds(memories) else "fail",
            "22 × words × 2 × ports",
            "march_ss_cycles matches that expression on every memory."
            if march_cycle_formula_holds(memories)
            else "march_ss_cycles does not match 22 × words × 2 × ports.",
        )
    )
    checks.append(
        _check(
            "time-formula",
            "March SS time formula",
            "pass" if march_time_formula_holds(memories) else "fail",
            "cycles / test_clock_mhz",
            "march_ss_time_us matches cycles divided by the test clock, rounded to 0.01 µs.",
        )
    )
    checks.append(
        _check(
            "repair-time-formula",
            "Die repair time formula",
            "warn" if repair_time_formula_holds(dies) else "fail",
            "60 + 30×(fails>0) + 6×min(fails, 5)",
            "t_repair_ms matches that expression, so it is derived from march_failing_mems "
            "rather than a measured BIRA or BISR duration.",
        )
    )
    checks.append(
        _check(
            "total-time-sum",
            "Die total time identity",
            "pass" if total_time_is_component_sum(dies) else "fail",
            "sum of four components",
            "t_total_baseline_ms equals the sum of the four component columns on every die.",
        )
    )
    checks.append(
        _check(
            "final-bin-priority",
            "final_bin priority rule",
            "pass" if final_bin_matches_priority(dies) else "fail",
            "priority encoding",
            "final_bin keeps one label in the order scan, unrepairable, retention, dynamic, "
            "Vmin-corner, repaired, pass. Concurrent flags stay on their own columns.",
        )
    )

    serial_ms = float(memories["march_ss_time_us"].sum()) / 1000.0
    die_march = float(dies["t_march_ms"].mean())
    checks.append(
        _check(
            "two-time-models",
            "Two March time quantities",
            "warn",
            f"inventory serial sum {serial_ms:.3f} ms; die mean t_march_ms {die_march:.3f} ms",
            "Inventory March SS time and die-level March baseline time are different quantities. "
            "They are not added together.",
        )
    )

    wafer_sizes = dies.groupby("wafer_id").size()
    lot_count = int(dies["lot_id"].nunique())
    wafer_count = int(dies["wafer_id"].nunique())
    checks.append(
        _check(
            "population-shape",
            "Lot and wafer population",
            "pass" if lot_count == 20 and wafer_count == 240 and wafer_sizes.nunique() == 1 else "fail",
            f"{lot_count} lots, {wafer_count} wafers, {int(wafer_sizes.iloc[0]) if len(wafer_sizes) else 0} dies on the first wafer size",
            "Dies per wafer are identical across wafers."
            if wafer_sizes.nunique() == 1
            else "Dies per wafer are not identical.",
            expected="20 lots, 240 wafers, one dies-per-wafer value",
        )
    )

    failures = sum(item.status == "fail" for item in checks)
    warnings = sum(item.status == "warn" for item in checks)
    passed = sum(item.status == "pass" for item in checks)
    status = "fail" if failures else "warn" if warnings else "pass"
    return ValidationReport(
        status=status,
        passed=passed,
        warnings=warnings,
        failures=failures,
        synthetic_notice=SYNTHETIC_NOTICE,
        checks=checks,
    )
