"""Train and export the 3-stage B04 (DC Parametric) ML models on PMIC_B04_ML_Dataset_v3.xlsx."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    average_precision_score,
    f1_score,
    mean_absolute_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    root_mean_squared_error,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

from dc_parametric.features import (
    ACCURACY_BUDGET_MV,
    GB_CAT_COLS,
    GB_NUM_COLS,
    GROUND_BOUNCE_LIMIT_MV,
    WF_CAT_COLS,
    WF_NUM_COLS,
    build_ground_bounce_feature_frame,
    build_waveform_feature_frame,
    check_spec_pass,
)

SEED = 42
MAX_ARTIFACT_MB = 10.0
ANNUAL_VOLUME_UNITS = 48_000_000
SITES = 8
DIE_TIME_MS = 3750.0
D8_RAW_MS = 3.6
D8_NET_MS = 0.0


def _make_preprocessor(num_cols: list[str], cat_cols: list[str], scale_num: bool) -> ColumnTransformer:
    num_t = StandardScaler() if scale_num else "passthrough"
    return ColumnTransformer([
        ("num", num_t, num_cols),
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat_cols),
    ])


def _tune_f1_threshold(y_true: np.ndarray, probs: np.ndarray) -> float:
    best_th, best_f1 = 0.5, -1.0
    for th in np.linspace(0.05, 0.95, 37):
        score = f1_score(y_true, (probs >= th).astype(int), zero_division=0)
        if score > best_f1:
            best_f1, best_th = score, float(th)
    return best_th


def _compute_dataset_analytics(
    die: pd.DataFrame,
    meas: pd.DataFrame,
    wf_feat: pd.DataFrame,
    pct: pd.DataFrame,
) -> dict:
    """Compute real, auditable settle, midpoint, unique-catch, and D7-D11 metrics from the dataset."""
    # Phase targets from Phase_Config_Targets
    def _phase_ms(config_id: str, fallback: float) -> float:
        m = pct.loc[pct["CONFIG_ID"] == config_id, "TARGET_B04_TIME_MS"]
        return float(m.iloc[0]) if not m.empty else fallback

    phase_progression = {
        "phase0_baseline": _phase_ms("BASELINE_P0", 310.0),
        "phase1_settle_samples": _phase_ms("PHASE_1_SETTLE_SAMPLES", 119.0),
        "phase2_endpoint_loads": _phase_ms("PHASE_2_ENDPOINT_LOADS", 81.0),
        "phase3_concurrent": _phase_ms("PHASE_3_CONCURRENT", 59.0),
        "phase3_plus_d8_serialized": _phase_ms("PHASE_3_PLUS_D8", 62.6),
    }

    # Settle cutoff verification (> 4 mV vs SETTLED_VALUE_V)
    settle_verification = []
    for tt, w_prev, w_opt, t_prev, t_opt, t_base in [
        ("VOH", "W10_V", "W11_V", 0.7, 0.8, 2.0),
        ("VOL", "W09_V", "W10_V", 0.6, 0.7, 1.4),
        ("LDO", "W11_V", "W12_V", 4.0, 4.5, 10.0),
    ]:
        sub = wf_feat[wf_feat["TEST_TYPE"] == tt]
        non_ss = sub["B04_DEFECT_MECHANISM"] != "SLOW_SETTLE"
        err_prev = (sub[w_prev] - sub["SETTLED_VALUE_V"]).abs() * 1000.0
        err_opt = (sub[w_opt] - sub["SETTLED_VALUE_V"]).abs() * 1000.0
        settle_verification.append({
            "test_type": tt,
            "baseline_ms": t_base,
            "optimized_ms": t_opt,
            "earlier_ms": t_prev,
            "non_slow_total": int(non_ss.sum()),
            "earlier_gt_4mv": int((err_prev[non_ss] > ACCURACY_BUDGET_MV).sum()),
            "optimized_gt_4mv": int((err_opt[non_ss] > ACCURACY_BUDGET_MV).sum()),
        })

    # Midpoint load fail-alone proof (4 mA for VOH/VOL, 50 mA for LDO)
    midpoint_proof = []
    for tt, mid_load in [("VOH", 4.0), ("VOL", 4.0), ("LDO", 50.0)]:
        sub = meas[meas["TEST_TYPE"] == tt]
        piv = sub.pivot_table(
            index=["ECID", "PIN_ID"],
            columns="LOAD_SETPOINT_MA",
            values="GOLDEN_PASS_FAIL",
            aggfunc=lambda s: int((s.astype(str).str.upper() == "FAIL").any()),
        )
        if mid_load in piv.columns:
            ep_cols = [c for c in piv.columns if c != mid_load]
            mid_only = int(((piv[mid_load] == 1) & (piv[ep_cols].sum(axis=1) == 0)).sum())
            total_pairs = int(len(piv))
        else:
            mid_only, total_pairs = 0, 0
        midpoint_proof.append({
            "test_type": tt,
            "midpoint_ma": mid_load,
            "fail_alone_count": mid_only,
            "total_die_pin_pairs": total_pairs,
        })

    # Die-level fail flags across core 4 + D7..D11
    fail_m = meas["GOLDEN_PASS_FAIL"].astype(str).str.upper() == "FAIL"
    m_die = pd.DataFrame({
        "ECID": die["ECID"],
        "VOH": die["ECID"].isin(meas.loc[fail_m & (meas["TEST_TYPE"] == "VOH"), "ECID"]),
        "VOL": die["ECID"].isin(meas.loc[fail_m & (meas["TEST_TYPE"] == "VOL"), "ECID"]),
        "LDO": die["ECID"].isin(meas.loc[fail_m & (meas["TEST_TYPE"] == "LDO"), "ECID"]),
        "Thresholds": die["B04_THRESHOLD_RESULT"].astype(str).str.upper() == "FAIL",
        "D7": die["D7_RESULT"].astype(str).str.upper() == "FAIL",
        "D8": die["D8_RESULT"].astype(str).str.upper() == "FAIL",
        "D9": die["D9_RESULT"].astype(str).str.upper() == "FAIL",
        "D10": die["D10_RESULT"].astype(str).str.upper() == "FAIL",
        "D11": die["D11_RESULT"].astype(str).str.upper() == "FAIL",
    })

    core_names = ["VOH", "VOL", "LDO", "Thresholds"]
    unique_catches_dataset = []
    for name in core_names:
        others = m_die[[c for c in core_names if c != name]].any(axis=1)
        fails = m_die[name]
        uniq = fails & (~others)
        example_ecid = str(die.loc[uniq, "ECID"].iloc[0]) if uniq.any() else None
        example_detail = None
        if example_ecid and name in ("VOH", "VOL", "LDO"):
            ex_rows = meas[(meas["ECID"] == example_ecid) & (meas["TEST_TYPE"] == name) & fail_m]
            if not ex_rows.empty:
                r = ex_rows.iloc[0]
                example_detail = (
                    f"{example_ecid} ({r['PIN_ID']} @ {int(r['LOAD_SETPOINT_MA'])} mA) "
                    f"measured {float(r['GOLDEN_VALUE_V']):.4f} V"
                )
        elif example_ecid and name == "Thresholds":
            example_detail = f"{example_ecid} failed 0.99 V / 2.31 V dual-point input threshold check"
        unique_catches_dataset.append({
            "test": name,
            "total_fails": int(fails.sum()),
            "unique_catches": int(uniq.sum()),
            "shared_fails": int((fails & others).sum()),
            "example_ecid": example_ecid,
            "example_detail": example_detail,
        })

    # D7-D11 coverage stats from Die_Context_B04
    all_names = core_names + ["D7", "D8", "D9", "D10", "D11"]
    d_specs = [
        ("D7", "Input Hysteresis", "D7_MIN_HYSTERESIS_V", "V", "≥ 0.200 V", "WS1 (25 °C)", "Excluded (WS1 Default)",
         "Noisy/flickering input switching when rising vs. falling threshold gap is too small.",
         "Adds WS1 time (extra rising + falling checks per pin). Excluded from default PHASE_3_PLUS_D8 target because it is optional in the spec and lacks measured ms cost, Final Test (FT) coverage confirmation, and real-silicon DPPM data — tracked for future sign-off."),
        ("D8", "Pull-Up / Pull-Down Current", "D8_WORST_PULL_UA", "µA", "25.0–100.0 µA", "WS1 (25 °C)", "Included in WS1",
         "Floating I/O pins from missing/bad internal pull resistors.",
         "3.6 ms raw — 0.0 ms net (overlapped inside LDO's 9.0 ms settle wait; 62.6 ms total if serialized). Explicitly required in the recommended PHASE_3_PLUS_D8 WS1 target."),
        ("D9", "Each Drive Strength", "D9_MIN_MARGIN_V", "V", "≥ 0.000 V", "WS1 (25 °C)", "Excluded (WS1 Default)",
         "Output voltage margin failures in non-default programmable drive modes.",
         "Adds WS1 time (repeats VOH/VOL checks per extra drive mode). Excluded from default PHASE_3_PLUS_D8 target because it is optional in the spec and awaits FT coverage + real-silicon DPPM/ms sign-off — tracked for future sign-off."),
        ("D10", "LDO Line Regulation", "D10_LINE_REG_MVPV", "mV/V", "≤ 5.0 mV/V", "WS1 (25 °C)", "Excluded (WS1 Default)",
         "LDO output drift when input supply voltage steps up or down.",
         "Adds WS1 time (supply step + extra LDO re-settle wait). Excluded from default PHASE_3_PLUS_D8 target because it is optional in the spec and awaits FT coverage + real-silicon DPPM/ms sign-off — tracked for future sign-off."),
        ("D11", "LDO at Hot", "D11_LDO_HOT_V", "V", "1.764–1.836 V", "WS2 (Hot)", "Deferred to WS2 (Hot)",
         "LDO regulation failures under high-temperature leakage and droop.",
         "0.0 ms WS1 impact — not skipped, just out of scope for 25 °C WS1; belongs in the hot wafer-sort stage (WS2)."),
    ]
    coverage_d7_d11 = []
    for did, name, vcol, unit, limit_text, insertion, status, purpose, time_impact in d_specs:
        others = m_die[[c for c in all_names if c != did]].any(axis=1)
        fails = m_die[did]
        uniq = fails & (~others)
        ex_row = die.loc[fails].iloc[0] if fails.any() else None
        ex_ecid = str(ex_row["ECID"]) if ex_row is not None else None
        ex_val = round(float(ex_row[vcol]), 4) if ex_row is not None else None
        coverage_d7_d11.append({
            "id": did,
            "name": name,
            "status": status,
            "insertion": insertion,
            "limit_text": limit_text,
            "total_fails": int(fails.sum()),
            "unique_catches": int(uniq.sum()),
            "dataset_dice": int(len(die)),
            "example_ecid": ex_ecid,
            "example_value": f"{ex_val} {unit}" if ex_val is not None else None,
            "purpose": purpose,
            "time_impact": time_impact,
        })

    return {
        "total_dice": int(len(die)),
        "phase_progression": phase_progression,
        "settle_verification": settle_verification,
        "midpoint_proof": midpoint_proof,
        "unique_catches_dataset": unique_catches_dataset,
        "coverage_d7_d11": coverage_d7_d11,
    }


def train_pipeline(dataset_path: Path, output_dir: Path) -> dict:
    """Train all 3 B04 stages using official SPLIT_ID and save compressed joblib artifacts."""
    xl = pd.ExcelFile(dataset_path)
    die = xl.parse("Die_Context_B04")
    meas = xl.parse("B04_Measurements")
    wf = xl.parse("B04_Settle_Waveforms")
    pct = xl.parse("Phase_Config_Targets")

    # ------------------------------------------------------------------
    # Prepare Waveform Frame (Stages 1 & 2)
    # ------------------------------------------------------------------
    wf_joined = wf.merge(
        meas[["MEAS_ID", "PIN_GROUP", "ACTUAL_LOAD_MA", "SUPPLY_V", "SETTLED_VALUE_V", "P1_ERROR_MV", "GOLDEN_PASS_FAIL"]],
        on="MEAS_ID",
        how="left",
    ).merge(
        die[
            [
                "ECID",
                "SPLIT_ID",
                "B04_DEFECT_MECHANISM",
                "R_NORM",
                "CONTACT_RES_OHM",
                "TESTER_ID",
                "PROBE_CARD_ID",
                "CONT_WORST_V",
                "VREF_TRIM_MV",
                "LDO1_VOUT_LL_V",
            ]
        ],
        on="ECID",
        how="left",
    )
    wf_feat = build_waveform_feature_frame(wf_joined)
    wf_feat["EXCEEDS_4MV_BUDGET"] = (wf_feat["P1_ERROR_MV"].abs() > ACCURACY_BUDGET_MV).astype(int)
    wf_feat["RESIDUAL_MV"] = (wf_feat["SETTLED_VALUE_V"] - wf_feat["W_LAST_V"]) * 1000.0

    wf_tr = wf_feat[wf_feat["SPLIT_ID"] == "train"]
    wf_va = wf_feat[wf_feat["SPLIT_ID"] == "validation"]
    wf_te = wf_feat[wf_feat["SPLIT_ID"] == "test"]

    wf_cols = WF_NUM_COLS + WF_CAT_COLS

    # Stage 1: Early-Settle Slow-Settle Gate (XGBoost) — unchanged model logic
    y1_tr = wf_tr["EXCEEDS_4MV_BUDGET"].values
    y1_va = wf_va["EXCEEDS_4MV_BUDGET"].values
    y1_te = wf_te["EXCEEDS_4MV_BUDGET"].values
    spw1 = max(1, int((len(y1_tr) - y1_tr.sum()) / max(1, y1_tr.sum())))

    stage1_gate = Pipeline([
        ("pre", _make_preprocessor(WF_NUM_COLS, WF_CAT_COLS, scale_num=False)),
        (
            "clf",
            XGBClassifier(
                n_estimators=250,
                max_depth=4,
                learning_rate=0.05,
                subsample=0.85,
                colsample_bytree=0.85,
                scale_pos_weight=spw1,
                eval_metric="logloss",
                random_state=SEED,
                n_jobs=-1,
            ),
        ),
    ])
    stage1_gate.fit(wf_tr[wf_cols], y1_tr)
    p1_va = stage1_gate.predict_proba(wf_va[wf_cols])[:, 1]
    p1_te = stage1_gate.predict_proba(wf_te[wf_cols])[:, 1]
    th1 = _tune_f1_threshold(y1_va, p1_va)
    pred1_te = (p1_te >= th1).astype(int)

    # Stage 2: Settled-Voltage Residual Estimator (Random Forest) — unchanged model logic
    y2_tr = wf_tr["RESIDUAL_MV"].values
    y2_te = wf_te["RESIDUAL_MV"].values

    stage2_residual = Pipeline([
        ("pre", _make_preprocessor(WF_NUM_COLS, WF_CAT_COLS, scale_num=False)),
        (
            "reg",
            RandomForestRegressor(
                n_estimators=250,
                max_depth=14,
                min_samples_leaf=2,
                random_state=SEED,
                n_jobs=-1,
            ),
        ),
    ])
    stage2_residual.fit(wf_tr[wf_cols], y2_tr)
    pred2_te = stage2_residual.predict(wf_te[wf_cols])
    err2_te = np.abs(pred2_te - y2_te)
    non_ss = (wf_te["B04_DEFECT_MECHANISM"] != "SLOW_SETTLE").values
    is_ss = ~non_ss

    # Calculate test escapes strictly under production policy:
    # - Fast-settle rows (pred1 == 0): decide pass/fail using measured W_LAST_V
    # - Slow-settle rows (pred1 == 1): routed to full wait (no early escape)
    escape_dies: set[str] = set()
    for idx, (_, row) in enumerate(wf_te.iterrows()):
        if pred1_te[idx] == 1:
            continue
        golden_pf = str(row.get("GOLDEN_PASS_FAIL", "")).upper()
        if golden_pf == "FAIL":
            if check_spec_pass(str(row["TEST_TYPE"]), float(row["W_LAST_V"])):
                escape_dies.add(str(row["ECID"]))
    test_dies_count = int((die["SPLIT_ID"] == "test").sum())
    test_escapes = len(escape_dies)
    escape_risk_ppm = round((test_escapes / max(1, test_dies_count)) * 1_000_000.0, 2)

    # ------------------------------------------------------------------
    # Prepare Phase 3 VOL Ground-Bounce Frame (Stage 3) — unchanged model logic
    # ------------------------------------------------------------------
    vol_joined = meas[meas["TEST_TYPE"] == "VOL"].merge(
        die[
            [
                "ECID",
                "SPLIT_ID",
                "R_NORM",
                "CONTACT_RES_OHM",
                "TESTER_ID",
                "HANDLER_PROBER_ID",
                "PROBE_CARD_ID",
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
            ]
        ],
        on="ECID",
        how="left",
    )
    gb_feat = build_ground_bounce_feature_frame(vol_joined)
    gb_feat["GB_SHIFT_MV"] = (gb_feat["CONCURRENT_READING_V"] - gb_feat["CURRENT_READING_V"]) * 1000.0
    gb_feat["GB_GT_2MV"] = (gb_feat["GB_SHIFT_MV"].abs() > GROUND_BOUNCE_LIMIT_MV).astype(int)

    gb_tr = gb_feat[gb_feat["SPLIT_ID"] == "train"]
    gb_va = gb_feat[gb_feat["SPLIT_ID"] == "validation"]
    gb_te = gb_feat[gb_feat["SPLIT_ID"] == "test"]
    gb_cols = GB_NUM_COLS + GB_CAT_COLS

    y3_cls_tr = gb_tr["GB_GT_2MV"].values
    y3_cls_va = gb_va["GB_GT_2MV"].values
    y3_cls_te = gb_te["GB_GT_2MV"].values

    stage3_gb_risk = Pipeline([
        ("pre", _make_preprocessor(GB_NUM_COLS, GB_CAT_COLS, scale_num=True)),
        ("clf", LogisticRegression(max_iter=2000, class_weight="balanced", random_state=SEED)),
    ])
    stage3_gb_risk.fit(gb_tr[gb_cols], y3_cls_tr)
    p3_va = stage3_gb_risk.predict_proba(gb_va[gb_cols])[:, 1]
    p3_te = stage3_gb_risk.predict_proba(gb_te[gb_cols])[:, 1]
    th3 = _tune_f1_threshold(y3_cls_va, p3_va)
    pred3_te = (p3_te >= th3).astype(int)

    stage3_gb_shift = Pipeline([
        ("pre", _make_preprocessor(GB_NUM_COLS, GB_CAT_COLS, scale_num=True)),
        ("reg", Ridge(alpha=1.0)),
    ])
    stage3_gb_shift.fit(gb_tr[gb_cols], gb_tr["GB_SHIFT_MV"].values)
    pred3_shift_te = stage3_gb_shift.predict(gb_te[gb_cols])

    shift_vals_te = gb_te["GB_SHIFT_MV"].values
    shift_abs_te = np.abs(shift_vals_te)

    # Dataset analytics (D7-D11, unique catches, settle verification, midpoint proof)
    analytics = _compute_dataset_analytics(die, meas, wf_feat, pct)
    pp = analytics["phase_progression"]
    baseline_ms = pp["phase0_baseline"]
    optimized_ms = pp["phase3_concurrent"]
    saved_ms = round(baseline_ms - optimized_ms, 2)
    reduction_pct = round(100.0 * saved_ms / baseline_ms, 2)
    tester_hours_saved = int(round((saved_ms / 1000.0 / 3600.0) * ANNUAL_VOLUME_UNITS / SITES))

    # ------------------------------------------------------------------
    # Save Lightweight Artifacts (< 10 MB)
    # ------------------------------------------------------------------
    output_dir.mkdir(parents=True, exist_ok=True)
    bundle = {
        "stage1_slow_settle_gate": stage1_gate,
        "stage1_threshold": th1,
        "stage2_residual_regressor": stage2_residual,
        "stage3_gb_risk_classifier": stage3_gb_risk,
        "stage3_threshold": th3,
        "stage3_gb_shift_regressor": stage3_gb_shift,
    }
    model_path = output_dir / "b04_models.joblib"
    joblib.dump(bundle, model_path, compress=3)
    size_mb = model_path.stat().st_size / (1024.0 * 1024.0)
    if size_mb >= MAX_ARTIFACT_MB:
        raise RuntimeError(f"Model artifact {size_mb:.2f} MB exceeds {MAX_ARTIFACT_MB} MB limit")

    metrics = {
        "dataset": dataset_path.name,
        "total_dice": analytics["total_dice"],
        "artifact_size_mb": round(size_mb, 3),
        "tto_summary": {
            "block_id": "dc_parametric",
            "baseline_ms": baseline_ms,
            "optimized_ms": optimized_ms,
            "saved_ms": saved_ms,
            "reduction_pct": reduction_pct,
            "d8_enabled": True,
            "d8_raw_ms": D8_RAW_MS,
            "d8_net_ms": D8_NET_MS,
            "serialized_d8_ms": pp["phase3_plus_d8_serialized"],
            "accuracy_budget_mv": ACCURACY_BUDGET_MV,
            "ground_bounce_limit_mv": GROUND_BOUNCE_LIMIT_MV,
            "tester_hours_saved_per_year": tester_hours_saved,
            "annual_volume_units": ANNUAL_VOLUME_UNITS,
            "sites": SITES,
            "die_time_ms": DIE_TIME_MS,
            "phase_progression_ms": {
                "phase0_baseline": pp["phase0_baseline"],
                "phase1_settle_samples": pp["phase1_settle_samples"],
                "phase2_endpoint_loads": pp["phase2_endpoint_loads"],
                "phase3_concurrent": pp["phase3_concurrent"],
            },
            "escape_risk_ppm": escape_risk_ppm,
            "test_escapes": test_escapes,
            "test_dies_count": test_dies_count,
        },
        "stage1_slow_settle_gate": {
            "algorithm": "XGBClassifier",
            "threshold": round(th1, 4),
            "test_roc_auc": round(float(roc_auc_score(y1_te, p1_te)), 4),
            "test_pr_auc": round(float(average_precision_score(y1_te, p1_te)), 4),
            "test_f1": round(float(f1_score(y1_te, pred1_te, zero_division=0)), 4),
            "test_recall": round(float(recall_score(y1_te, pred1_te, zero_division=0)), 4),
            "test_precision": round(float(precision_score(y1_te, pred1_te, zero_division=0)), 4),
            "test_positives": int(y1_te.sum()),
            "test_rows": int(len(y1_te)),
        },
        "stage2_settle_residual": {
            "algorithm": "RandomForestRegressor",
            "accuracy_budget_mv": ACCURACY_BUDGET_MV,
            "test_mae_mv": round(float(mean_absolute_error(y2_te, pred2_te)), 4),
            "test_rmse_mv": round(float(root_mean_squared_error(y2_te, pred2_te)), 4),
            "non_slow_settle_max_mv": round(float(np.max(err2_te[non_ss])), 4),
            "slow_settle_mae_mv": round(float(np.mean(err2_te[is_ss])), 4) if is_ss.any() else 0.0,
            "slow_settle_max_mv": round(float(np.max(err2_te[is_ss])), 4) if is_ss.any() else 0.0,
            "within_4mv_pct": round(float(100.0 * np.mean(err2_te <= ACCURACY_BUDGET_MV)), 2),
            "test_r2": round(float(r2_score(y2_te, pred2_te)), 4),
        },
        "stage3_ground_bounce": {
            "risk_algorithm": "LogisticRegression",
            "shift_algorithm": "Ridge",
            "ground_bounce_limit_mv": GROUND_BOUNCE_LIMIT_MV,
            "threshold": round(th3, 4),
            "test_roc_auc": round(float(roc_auc_score(y3_cls_te, p3_te)), 4),
            "test_pr_auc": round(float(average_precision_score(y3_cls_te, p3_te)), 4),
            "test_f1": round(float(f1_score(y3_cls_te, pred3_te, zero_division=0)), 4),
            "shift_test_mae_mv": round(float(mean_absolute_error(shift_vals_te, pred3_shift_te)), 4),
            "shift_test_mean_mv": round(float(np.mean(shift_abs_te)), 4),
            "shift_test_max_mv": round(float(np.max(shift_abs_te)), 4),
            "shift_test_exceedances": int(y3_cls_te.sum()),
            "shift_test_rows": int(len(y3_cls_te)),
        },
        "settle_verification": analytics["settle_verification"],
        "midpoint_proof": analytics["midpoint_proof"],
        "unique_catches_dataset": analytics["unique_catches_dataset"],
        "coverage_d7_d11": analytics["coverage_d7_d11"],
    }

    metrics_path = output_dir / "metrics.json"
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Train B04 DC Parametric ML models")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "PMIC_B04_ML_Dataset_v3.xlsx",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "artifacts",
    )
    args = parser.parse_args()
    metrics = train_pipeline(args.dataset, args.output_dir)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
