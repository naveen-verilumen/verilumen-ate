"""Shared leakage-free feature engineering and spec constants for B04 (DC Parametric)."""

from __future__ import annotations

from typing import Iterable, Mapping
import numpy as np
import pandas as pd

# Spec limits from B04_Limits & DC_Parametric_Problem_Summary
B04_LIMITS = {
    "VOH": {"lsl": 2.400, "usl": None},
    "VOL": {"lsl": None, "usl": 0.400},
    "LDO": {"lsl": 1.764, "usl": 1.836},
}
THRESHOLD_LIMITS = {
    "vil_fall_lsl_v": 0.99,
    "vih_rise_usl_v": 2.31,
}
PHASE2_ENDPOINT_LOADS_MA = {
    "VOH": (1.0, 8.0),
    "VOL": (1.0, 8.0),
    "LDO": (0.0, 100.0),
}
PHASE2_DROPPED_LOADS_MA = {
    "VOH": (4.0,),
    "VOL": (4.0,),
    "LDO": (50.0,),
}
ACCURACY_BUDGET_MV = 4.0
GROUND_BOUNCE_LIMIT_MV = 2.0

# Phase 1 waveform cutoff index (1-based inclusive Wxx_V count)
# VOL: 0.7 ms -> W10_V, VOH: 0.8 ms -> W11_V, LDO: 4.5 ms -> W12_V
PHASE1_WAVEFORM_END_IDX = {
    "VOL": 10,
    "VOH": 11,
    "LDO": 12,
}

# Exact sample timestamps (ms) from Data_Dictionary_ML (W01_V .. W20_V)
WAVEFORM_SAMPLE_TIMES_MS = {
    "PIN": [
        0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7,
        0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4, 1.6, 1.8, 2.0,
    ],
    "LDO": [
        0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 3.5,
        4.0, 4.5, 5.0, 5.5, 6.0, 6.5, 7.0, 8.0, 9.0, 10.0,
    ],
}

WF_NUM_COLS = [
    "LOAD_SETPOINT_MA",
    "ACTUAL_LOAD_MA",
    "SUPPLY_V",
    "R_NORM",
    "CONTACT_RES_OHM",
    "CONT_WORST_V",
    "VREF_TRIM_MV",
    "LDO1_VOUT_LL_V",
    "W_FIRST_V",
    "W_MID_V",
    "W_PREV2_V",
    "W_PREV1_V",
    "W_LAST_V",
    "DELTA_LAST_1_MV",
    "DELTA_LAST_2_MV",
    "DELTA_MID_LAST_MV",
    "ABS_DELTA_LAST_1_MV",
    "ABS_DELTA_LAST_2_MV",
    "TAIL_STD_MV",
]
WF_CAT_COLS = ["TEST_TYPE", "PIN_ID", "PIN_GROUP", "TESTER_ID", "PROBE_CARD_ID"]

GB_NUM_COLS = [
    "LOAD_SETPOINT_MA",
    "ACTUAL_LOAD_MA",
    "SUPPLY_V",
    "R_NORM",
    "CONTACT_RES_OHM",
    "SITE",
    "RETEST_FLAG",
    "RETEST_COUNT",
    "CONT_WORST_V",
    "PSW_LEAK_NA",
    "IQ_SHDN_UA",
    "IDDQ_UA",
    "IDDQ_NNR_SIGMA",
    "VREF_TRIM_MV",
    "LDO1_VOUT_LL_V",
    "MEAN_4_V",
    "STD_4_MV",
]
GB_CAT_COLS = ["PIN_ID", "PIN_GROUP", "TESTER_ID", "HANDLER_PROBER_ID", "PROBE_CARD_ID"]


def extract_early_waveform_stats(test_type: str, points: Iterable[float]) -> dict[str, float]:
    """Compute early-settle features strictly up to the Phase 1 wait cutoff."""
    end_idx = PHASE1_WAVEFORM_END_IDX.get(str(test_type).upper(), 10)
    arr = np.asarray(list(points)[:end_idx], dtype=float)
    if arr.size < 3:
        raise ValueError(f"Expected at least 3 waveform points, got {arr.size}")

    w_first = float(arr[0])
    w_mid = float(arr[len(arr) // 2])
    w_prev2 = float(arr[-3])
    w_prev1 = float(arr[-2])
    w_last = float(arr[-1])

    return {
        "W_FIRST_V": w_first,
        "W_MID_V": w_mid,
        "W_PREV2_V": w_prev2,
        "W_PREV1_V": w_prev1,
        "W_LAST_V": w_last,
        "DELTA_LAST_1_MV": (w_last - w_prev1) * 1000.0,
        "DELTA_LAST_2_MV": (w_last - w_prev2) * 1000.0,
        "DELTA_MID_LAST_MV": (w_last - w_mid) * 1000.0,
        "ABS_DELTA_LAST_1_MV": abs(w_last - w_prev1) * 1000.0,
        "ABS_DELTA_LAST_2_MV": abs(w_last - w_prev2) * 1000.0,
        "TAIL_STD_MV": float(np.std(arr[-3:]) * 1000.0),
    }


def build_waveform_feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Attach early-settle features to a joined waveform DataFrame without post-wait leakage."""
    rows = []
    for _, row in df.iterrows():
        tt = str(row["TEST_TYPE"]).upper()
        end_idx = PHASE1_WAVEFORM_END_IDX.get(tt, 10)
        pts = [float(row[f"W{i:02d}_V"]) for i in range(1, end_idx + 1)]
        rows.append(extract_early_waveform_stats(tt, pts))
    feat_df = pd.DataFrame(rows, index=df.index)
    return pd.concat([df, feat_df], axis=1)


def build_ground_bounce_feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Attach 4-sample summary features for Phase 3 VOL ground-bounce modeling."""
    out = df.copy()
    s_cols = ["RAW_S01_V", "RAW_S02_V", "RAW_S03_V", "RAW_S04_V"]
    out["MEAN_4_V"] = out[s_cols].mean(axis=1)
    out["STD_4_MV"] = out[s_cols].std(axis=1) * 1000.0
    return out


def check_spec_pass(test_type: str, voltage_v: float) -> bool:
    """Evaluate a predicted voltage against B04_Limits."""
    spec = B04_LIMITS[str(test_type).upper()]
    if spec["lsl"] is not None and voltage_v < spec["lsl"]:
        return False
    if spec["usl"] is not None and voltage_v > spec["usl"]:
        return False
    return True


def check_threshold_pass(
    *,
    vt_fall_v: float | None = None,
    vt_rise_v: float | None = None,
    pass_at_0v99: bool | None = None,
    pass_at_2v31: bool | None = None,
) -> dict[str, object]:
    """Evaluate dual-point input threshold pass/fail at 0.99 V (VIL) and 2.31 V (VIH)."""
    vil_limit = THRESHOLD_LIMITS["vil_fall_lsl_v"]
    vih_limit = THRESHOLD_LIMITS["vih_rise_usl_v"]

    if vt_fall_v is not None:
        vil_pass = bool(vt_fall_v >= vil_limit)
        vil_margin_mv = round((vt_fall_v - vil_limit) * 1000.0, 2)
    elif pass_at_0v99 is not None:
        vil_pass = bool(pass_at_0v99)
        vil_margin_mv = None
    else:
        raise ValueError("Provide either vt_fall_v or pass_at_0v99 for the 0.99 V VIL check.")

    if vt_rise_v is not None:
        vih_pass = bool(vt_rise_v <= vih_limit)
        vih_margin_mv = round((vih_limit - vt_rise_v) * 1000.0, 2)
    elif pass_at_2v31 is not None:
        vih_pass = bool(pass_at_2v31)
        vih_margin_mv = None
    else:
        raise ValueError("Provide either vt_rise_v or pass_at_2v31 for the 2.31 V VIH check.")

    overall_pass = vil_pass and vih_pass
    return {
        "vil_limit_v": vil_limit,
        "vih_limit_v": vih_limit,
        "vt_fall_v": round(vt_fall_v, 4) if vt_fall_v is not None else None,
        "vt_rise_v": round(vt_rise_v, 4) if vt_rise_v is not None else None,
        "vil_pass_0v99": vil_pass,
        "vih_pass_2v31": vih_pass,
        "vil_margin_mv": vil_margin_mv,
        "vih_margin_mv": vih_margin_mv,
        "overall_pass": overall_pass,
        "result": "PASS" if overall_pass else "FAIL",
    }


def evaluate_phase2_load_point(
    test_type: str,
    load_ma: float,
    datasheet_light_load_cmos_limit: bool = True,
) -> dict[str, object]:
    """Classify a load point under Phase 2 end-point load rules and the no-slope-prediction guardrail."""
    tt = str(test_type).upper()
    endpoints = PHASE2_ENDPOINT_LOADS_MA.get(tt, ())
    dropped = PHASE2_DROPPED_LOADS_MA.get(tt, ())

    is_endpoint = any(abs(load_ma - ep) < 1e-6 for ep in endpoints)
    is_dropped_mid = any(abs(load_ma - dp) < 1e-6 for dp in dropped)

    if tt in ("VOH", "VOL"):
        active_loads = [1.0, 8.0] if datasheet_light_load_cmos_limit else [8.0]
        if is_dropped_mid:
            classification = "redundant_midpoint"
            rationale = (
                "4 mA mid-point load is dropped in Phase 2: under driver = Ron + offset, "
                "no defect fails 4 mA alone when 1 mA and 8 mA endpoints pass."
            )
        elif abs(load_ma - 1.0) < 1e-6 and not datasheet_light_load_cmos_limit:
            classification = "optional_light_load"
            rationale = (
                "1 mA light-load point is optional if datasheet confirms no separate light-load CMOS limit "
                "(reduces Phase 2 from 2 loads to 1 load at 8 mA)."
            )
        elif is_endpoint:
            classification = "required_endpoint"
            rationale = (
                "Endpoint load retained in Phase 2; heavy load (8 mA) is measured directly "
                "(no slope prediction from 1/4 mA, which was rejected at +5.2 DPPM)."
            )
        else:
            classification = "custom_load"
            rationale = "Non-standard load setpoint; Phase 2 endpoints are 1 mA and 8 mA."
    elif tt == "LDO":
        active_loads = [0.0, 100.0]
        if is_dropped_mid:
            classification = "redundant_midpoint"
            rationale = (
                "LDO 50 mA mid-point load is dropped in Phase 2; 0 mA and 100 mA endpoints bound regulation."
            )
        elif is_endpoint:
            classification = "required_endpoint"
            rationale = "LDO endpoint load (0 mA or 100 mA) retained in Phase 2."
        else:
            classification = "custom_load"
            rationale = "Non-standard LDO load; Phase 2 endpoints are 0 mA and 100 mA."
    else:
        active_loads = []
        classification = "not_applicable"
        rationale = "Load-point rule applies to VOH, VOL, and LDO."

    return {
        "test_type": tt,
        "load_ma": round(load_ma, 3),
        "classification": classification,
        "active_phase2_loads_ma": active_loads,
        "datasheet_light_load_cmos_limit": datasheet_light_load_cmos_limit,
        "slope_prediction_allowed": False,
        "rejected_slope_dppm": 5.2,
        "rationale": rationale,
    }


def build_single_waveform_row(payload: Mapping[str, object]) -> pd.DataFrame:
    """Construct a 1-row DataFrame for live waveform inference."""
    tt = str(payload["test_type"]).upper()
    stats = extract_early_waveform_stats(tt, payload["waveform_points_v"])  # type: ignore[arg-type]
    load_setpoint = float(payload.get("load_setpoint_ma") if payload.get("load_setpoint_ma") is not None else 8.0)
    actual_load = float(payload.get("actual_load_ma") if payload.get("actual_load_ma") is not None else load_setpoint)
    record = {
        "TEST_TYPE": tt,
        "PIN_ID": payload.get("pin_id", "DOUT0"),
        "PIN_GROUP": payload.get("pin_group", "A"),
        "TESTER_ID": payload.get("tester_id", "ATE01"),
        "PROBE_CARD_ID": payload.get("probe_card_id", "PC-A"),
        "LOAD_SETPOINT_MA": load_setpoint,
        "ACTUAL_LOAD_MA": actual_load,
        "SUPPLY_V": float(payload.get("supply_v", 3.3)),
        "R_NORM": float(payload.get("r_norm", 0.5)),
        "CONTACT_RES_OHM": float(payload.get("contact_res_ohm", 0.45)),
        "CONT_WORST_V": float(payload.get("cont_worst_v", -0.62)),
        "VREF_TRIM_MV": float(payload.get("vref_trim_mv", 1200.0)),
        "LDO1_VOUT_LL_V": float(payload.get("ldo1_vout_ll_v", 1.80)),
        **stats,
    }
    return pd.DataFrame([record])


def build_single_ground_bounce_row(payload: Mapping[str, object]) -> pd.DataFrame:
    """Construct a 1-row DataFrame for live Phase 3 VOL ground-bounce inference."""
    samples = np.asarray(payload["raw_samples_v"], dtype=float)
    if samples.size < 4:
        raise ValueError("Expected 4 raw samples (RAW_S01_V..RAW_S04_V)")
    s4 = samples[:4]
    load_setpoint = float(payload.get("load_setpoint_ma") if payload.get("load_setpoint_ma") is not None else 8.0)
    actual_load = float(payload.get("actual_load_ma") if payload.get("actual_load_ma") is not None else load_setpoint)
    record = {
        "PIN_ID": payload.get("pin_id", "DOUT0"),
        "PIN_GROUP": payload.get("pin_group", "A"),
        "TESTER_ID": payload.get("tester_id", "ATE01"),
        "HANDLER_PROBER_ID": payload.get("handler_prober_id", "PRB01"),
        "PROBE_CARD_ID": payload.get("probe_card_id", "PC-A"),
        "LOAD_SETPOINT_MA": load_setpoint,
        "ACTUAL_LOAD_MA": actual_load,
        "SUPPLY_V": float(payload.get("supply_v", 3.3)),
        "R_NORM": float(payload.get("r_norm", 0.5)),
        "CONTACT_RES_OHM": float(payload.get("contact_res_ohm", 0.45)),
        "SITE": float(payload.get("site", 1)),
        "RETEST_FLAG": float(payload.get("retest_flag", 0)),
        "RETEST_COUNT": float(payload.get("retest_count", 0)),
        "CONT_WORST_V": float(payload.get("cont_worst_v", -0.62)),
        "PSW_LEAK_NA": float(payload.get("psw_leak_na", 25.0)),
        "IQ_SHDN_UA": float(payload.get("iq_shdn_ua", 0.47)),
        "IDDQ_UA": float(payload.get("iddq_ua", 50.0)),
        "IDDQ_NNR_SIGMA": float(payload.get("iddq_nnr_sigma", 1.5)),
        "VREF_TRIM_MV": float(payload.get("vref_trim_mv", 1200.0)),
        "LDO1_VOUT_LL_V": float(payload.get("ldo1_vout_ll_v", 1.80)),
        "MEAN_4_V": float(np.mean(s4)),
        "STD_4_MV": float(np.std(s4, ddof=1) * 1000.0),
    }
    return pd.DataFrame([record])


BATCH_TEMPLATE_COLUMNS = [
    "DIE",
    "WAFER",
    "TEST_TYPE",
    "PIN_ID",
    "PIN_GROUP",
    "LOAD_SETPOINT_MA",
    "CONTACT_RES_OHM",
    "R_NORM",
    "W01_V",
    "W02_V",
    "W03_V",
    "W04_V",
    "W05_V",
    "W06_V",
    "W07_V",
    "W08_V",
    "W09_V",
    "W10_V",
    "W11_V",
    "W12_V",
    "RAW_S01_V",
    "RAW_S02_V",
    "RAW_S03_V",
    "RAW_S04_V",
    "VT_FALL_V",
    "VT_RISE_V",
    "MEASURED_SETTLED_V",
    "GOLDEN_VALUE_V",
    "GOLDEN_PASS_FAIL",
]


def generate_batch_template_csv() -> str:
    """Return a valid CSV template with sample VOH, VOL (with Stage 3), LDO, and THRESHOLD rows."""
    header = ",".join(BATCH_TEMPLATE_COLUMNS)
    rows = [
        "SYN01-W1-01-01,1,VOH,DOUT0,A,8.0,0.42,0.35,2.812,2.868,2.899,2.915,2.922,2.926,2.928,2.929,2.930,2.9305,2.9308,,,,,,,,,2.9310,PASS",
        "SYN01-W1-01-02,1,VOL,DOUT4,B,8.0,0.45,0.40,0.340,0.285,0.248,0.226,0.214,0.207,0.203,0.201,0.200,0.1995,,,0.198,0.199,0.1985,0.199,,,,0.1992,PASS",
        "SYN01-W1-01-03,1,LDO,LDO1_OUT,LDO,100.0,0.40,0.30,1.720,1.758,1.779,1.791,1.797,1.800,1.802,1.803,1.8035,1.8038,1.8040,1.8041,,,,,,,,1.8042,PASS",
        "SYN01-W1-01-04,1,THRESHOLD,DOUT0,A,,,,,,,,,,,,,,,,,,,,1.12,1.52,,,PASS",
    ]
    return "\n".join([header, *rows]) + "\n"


def _parse_optional_float(
    raw_val: object, col: str, row_num: int, errors: list[str], *, min_val: float | None = None, max_val: float | None = None
) -> float | None:
    if raw_val is None:
        return None
    s = str(raw_val).strip()
    if s == "" or s.lower() == "nan":
        return None
    try:
        val = float(s)
    except ValueError:
        errors.append(
            f"Row {row_num} (CSV line {row_num + 1}): {col} must be a number, got {s!r}. "
            f"Fix: enter a numeric decimal value for {col} without units (e.g. 0.45)."
        )
        return None
    if not np.isfinite(val):
        errors.append(
            f"Row {row_num} (CSV line {row_num + 1}): {col} must be finite, got {s!r}. "
            f"Fix: replace NaN/Inf in {col} with a finite decimal number."
        )
        return None
    if min_val is not None and val < min_val:
        range_str = f"{min_val} to {max_val}" if max_val is not None else f">= {min_val}"
        errors.append(
            f"Row {row_num} (CSV line {row_num + 1}): {col}={val} is below minimum {min_val}. "
            f"Fix: set {col} within the valid range ({range_str})."
        )
        return None
    if max_val is not None and val > max_val:
        range_str = f"{min_val} to {max_val}" if min_val is not None else f"<= {max_val}"
        errors.append(
            f"Row {row_num} (CSV line {row_num + 1}): {col}={val} exceeds maximum {max_val}. "
            f"Fix: set {col} within the valid range ({range_str})."
        )
        return None
    return val


def parse_and_validate_batch_csv(csv_text: str) -> tuple[list[dict[str, object]], list[str]]:
    """Parse and validate an uploaded CSV for batch inference, returning (rows, errors)."""
    import csv
    import io

    if not csv_text.strip():
        return [], [
            "Uploaded CSV file is empty. Fix: upload a non-empty CSV or click 'Download CSV template' to start."
        ]

    reader = csv.DictReader(io.StringIO(csv_text))
    if reader.fieldnames is None:
        return [], [
            "CSV header row is missing. Fix: include the header row from 'Download CSV template'."
        ]

    headers = [h.strip() for h in reader.fieldnames if h is not None]
    header_set = set(headers)
    errors: list[str] = []

    has_die = "DIE" in header_set or "ECID" in header_set
    if not has_die:
        errors.append(
            "Missing required column: DIE (or ECID). Fix: add a DIE (or ECID) column or use 'Download CSV template'."
        )
    for req in ("WAFER", "TEST_TYPE", "PIN_ID"):
        if req not in header_set:
            errors.append(
                f"Missing required column: {req}. Fix: add the {req} column or use 'Download CSV template'."
            )
    if errors:
        return [], errors

    raw_rows = list(reader)
    if not raw_rows:
        return [], [
            "CSV contains header only and no data rows. Fix: add at least one measurement row or use 'Download CSV template'."
        ]

    # Require W01_V..W10_V only if the file includes at least one non-THRESHOLD row
    has_waveform_rows = any(
        (r.get("TEST_TYPE") or "").strip().upper() != "THRESHOLD" for r in raw_rows
    )
    if has_waveform_rows:
        for w_idx in range(1, 11):
            col = f"W{w_idx:02d}_V"
            if col not in header_set:
                errors.append(
                    f"Missing required waveform column: {col}. Fix: include W01_V..W10_V (VOL needs 10, VOH needs 11, LDO needs 12) or use 'Download CSV template'."
                )
        if errors:
            return [], errors

    parsed_rows: list[dict[str, object]] = []
    for row_num, raw_row in enumerate(raw_rows, start=1):
        row = {k.strip(): (v.strip() if isinstance(v, str) else "") for k, v in raw_row.items() if k is not None}
        die_val = row.get("DIE") or row.get("ECID") or ""
        wafer_val = row.get("WAFER", "")
        pin_val = row.get("PIN_ID", "")
        tt_raw = row.get("TEST_TYPE", "").upper()

        row_errs: list[str] = []
        if not die_val:
            row_errs.append(
                f"Row {row_num} (CSV line {row_num + 1}): DIE/ECID is required. Fix: provide a non-empty die identifier."
            )
        if not wafer_val:
            row_errs.append(
                f"Row {row_num} (CSV line {row_num + 1}): WAFER is required. Fix: provide a wafer ID (e.g. 1)."
            )
        if not pin_val:
            row_errs.append(
                f"Row {row_num} (CSV line {row_num + 1}): PIN_ID is required. Fix: provide a pin name (e.g. DOUT0 or LDO1_OUT)."
            )
        if tt_raw not in (*PHASE1_WAVEFORM_END_IDX, "THRESHOLD"):
            row_errs.append(
                f"Row {row_num} (CSV line {row_num + 1}): TEST_TYPE must be one of VOH, VOL, LDO, THRESHOLD; got {tt_raw!r}. "
                f"Fix: set TEST_TYPE to VOH, VOL, LDO, or THRESHOLD."
            )

        wf_points: list[float] = []
        vt_fall_v: float | None = None
        vt_rise_v: float | None = None
        if tt_raw == "THRESHOLD":
            vt_fall_v = _parse_optional_float(row.get("VT_FALL_V"), "VT_FALL_V", row_num, row_errs, min_val=0.0, max_val=5.5)
            vt_rise_v = _parse_optional_float(row.get("VT_RISE_V"), "VT_RISE_V", row_num, row_errs, min_val=0.0, max_val=5.5)
            if vt_fall_v is None or vt_rise_v is None:
                row_errs.append(
                    f"Row {row_num} (CSV line {row_num + 1}): THRESHOLD requires VT_FALL_V (0.99 V check) and VT_RISE_V (2.31 V check). "
                    f"Fix: provide numeric VT_FALL_V and VT_RISE_V values."
                )
        else:
            end_idx = PHASE1_WAVEFORM_END_IDX.get(tt_raw, 10)
            for i in range(1, end_idx + 1):
                col = f"W{i:02d}_V"
                val = _parse_optional_float(row.get(col), col, row_num, row_errs)
                if val is None and col in header_set and not any(col in e for e in row_errs):
                    row_errs.append(
                        f"Row {row_num} (CSV line {row_num + 1}): {col} is required for {tt_raw}. "
                        f"Fix: fill W01_V..W{end_idx:02d}_V (VOL needs 10, VOH needs 11, LDO needs 12 points)."
                    )
                elif val is None and col not in header_set:
                    row_errs.append(
                        f"Row {row_num} (CSV line {row_num + 1}): missing column {col} required for {tt_raw}. "
                        f"Fix: add column {col} (VOL needs 10, VOH needs 11, LDO needs 12 points)."
                    )
                elif val is not None:
                    wf_points.append(val)

        load_ma = _parse_optional_float(row.get("LOAD_SETPOINT_MA"), "LOAD_SETPOINT_MA", row_num, row_errs, min_val=0.0, max_val=200.0)
        actual_load_ma = _parse_optional_float(row.get("ACTUAL_LOAD_MA"), "ACTUAL_LOAD_MA", row_num, row_errs, min_val=0.0, max_val=200.0)
        supply_v = _parse_optional_float(row.get("SUPPLY_V"), "SUPPLY_V", row_num, row_errs, min_val=1.0, max_val=5.5)
        r_norm = _parse_optional_float(row.get("R_NORM"), "R_NORM", row_num, row_errs, min_val=0.0, max_val=1.2)
        contact_res = _parse_optional_float(row.get("CONTACT_RES_OHM"), "CONTACT_RES_OHM", row_num, row_errs, min_val=0.0, max_val=10.0)
        cont_worst_v = _parse_optional_float(row.get("CONT_WORST_V"), "CONT_WORST_V", row_num, row_errs)
        vref_trim_mv = _parse_optional_float(row.get("VREF_TRIM_MV"), "VREF_TRIM_MV", row_num, row_errs)
        ldo_ll_v = _parse_optional_float(row.get("LDO1_VOUT_LL_V"), "LDO1_VOUT_LL_V", row_num, row_errs)

        # Stage 3 raw samples (all 4 or none)
        s_vals = [_parse_optional_float(row.get(f"RAW_S0{i}_V"), f"RAW_S0{i}_V", row_num, row_errs) for i in range(1, 5)]
        present_s = [v for v in s_vals if v is not None]
        raw_samples_v: list[float] | None = None
        if 0 < len(present_s) < 4:
            row_errs.append(
                f"Row {row_num} (CSV line {row_num + 1}): partial Stage 3 inputs; provide all 4 of RAW_S01_V..RAW_S04_V or leave all blank. "
                f"Fix: fill all 4 RAW_S01_V..RAW_S04_V cells or leave all 4 blank."
            )
        elif len(present_s) == 4:
            raw_samples_v = present_s

        measured_settled_v = _parse_optional_float(
            row.get("MEASURED_SETTLED_V") or row.get("SETTLED_VALUE_V"),
            "MEASURED_SETTLED_V",
            row_num,
            row_errs,
        )
        golden_value_v = _parse_optional_float(
            row.get("GOLDEN_VALUE_V") or row.get("FULL_TEST_VALUE_V"),
            "GOLDEN_VALUE_V",
            row_num,
            row_errs,
        )

        golden_pf_raw = (row.get("GOLDEN_PASS_FAIL") or "").upper()
        golden_pass: bool | None = None
        if golden_pf_raw:
            if golden_pf_raw in ("PASS", "1", "TRUE"):
                golden_pass = True
            elif golden_pf_raw in ("FAIL", "0", "FALSE"):
                golden_pass = False
            else:
                row_errs.append(
                    f"Row {row_num} (CSV line {row_num + 1}): GOLDEN_PASS_FAIL must be PASS or FAIL, got {golden_pf_raw!r}. "
                    f"Fix: set GOLDEN_PASS_FAIL to PASS or FAIL (or leave blank)."
                )
        elif golden_value_v is not None and tt_raw in B04_LIMITS:
            golden_pass = check_spec_pass(tt_raw, golden_value_v)

        if row_errs:
            errors.extend(row_errs)
            continue

        default_load_ma = 100.0 if tt_raw == "LDO" else 8.0
        parsed_rows.append({
            "row_num": row_num,
            "die": die_val,
            "wafer": wafer_val,
            "test_type": tt_raw,
            "pin_id": pin_val,
            "pin_group": row.get("PIN_GROUP") or ("LDO" if tt_raw == "LDO" else "A"),
            "tester_id": row.get("TESTER_ID") or "ATE01",
            "probe_card_id": row.get("PROBE_CARD_ID") or "PC-A",
            "handler_prober_id": row.get("HANDLER_PROBER_ID") or "PRB01",
            "waveform_points_v": wf_points,
            "load_setpoint_ma": load_ma if load_ma is not None else default_load_ma,
            "actual_load_ma": actual_load_ma,
            "supply_v": supply_v if supply_v is not None else 3.3,
            "r_norm": r_norm if r_norm is not None else 0.5,
            "contact_res_ohm": contact_res if contact_res is not None else 0.45,
            "cont_worst_v": cont_worst_v if cont_worst_v is not None else -0.62,
            "vref_trim_mv": vref_trim_mv if vref_trim_mv is not None else 1200.0,
            "ldo1_vout_ll_v": ldo_ll_v if ldo_ll_v is not None else 1.80,
            "raw_samples_v": raw_samples_v,
            "vt_fall_v": vt_fall_v,
            "vt_rise_v": vt_rise_v,
            "measured_settled_v": measured_settled_v,
            "golden_value_v": golden_value_v,
            "golden_pass": golden_pass,
        })

    if not parsed_rows and not errors:
        errors.append(
            "CSV contains header only and no data rows. Fix: add at least one measurement row or use 'Download CSV template'."
        )
    return parsed_rows, errors
