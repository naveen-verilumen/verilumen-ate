"""Inference wrapper for B04 (DC Parametric) with deterministic offline fallback."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Mapping

import joblib

from dc_parametric.features import (
    ACCURACY_BUDGET_MV,
    GROUND_BOUNCE_LIMIT_MV,
    build_single_ground_bounce_row,
    build_single_waveform_row,
    check_spec_pass,
    check_threshold_pass,
    evaluate_phase2_load_point,
)

logger = logging.getLogger(__name__)

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
MODEL_PATH = ARTIFACTS_DIR / "b04_models.joblib"
METRICS_PATH = ARTIFACTS_DIR / "metrics.json"


# Program-summary (full production lot) catch counts from PMIC-7A B04 Problem Summary
PROGRAM_SUMMARY_UNIQUE_CATCHES: dict[str, dict[str, Any]] = {
    "VOL": {
        "total_fails": 520,
        "unique_catches": 22,
        "shared_fails": 498,
        "why_example": (
            "On large production lots, 498 of 520 VOL-failing dice also fail another test "
            "(for example, a weak output pin or bad supply). Still, 22 dice fail ONLY VOL — "
            "meaning if VOL were removed, 22 bad chips would slip through to customers."
        ),
    },
    "VOH": {
        "total_fails": 450,
        "unique_catches": 450,
        "shared_fails": 0,
        "why_example": (
            "High-side driver resistance and pull-up defects drag VOH below 2.400 V even when "
            "VOL and LDO look normal. Every single one of those 450 fails is caught only by VOH."
        ),
    },
    "LDO": {
        "total_fails": 1750,
        "unique_catches": 1750,
        "shared_fails": 0,
        "why_example": (
            "Regulator load-droop and internal reference faults show up only on the LDO rail "
            "at 100 mA load — digital I/O pin checks cannot see them, so all 1,750 fails are unique."
        ),
    },
    "Thresholds": {
        "total_fails": 190,
        "unique_catches": 190,
        "shared_fails": 0,
        "why_example": (
            "Input buffer trip-point shifts fail logic switching at 0.99 V or 2.31 V even when "
            "DC output levels pass. Switching from a 10 mV sweep to a 2-point check keeps all 190 catches "
            "while slashing test time."
        ),
    },
}


class B04Predictor:
    """Loads compressed B04 artifacts or falls back deterministically when offline."""

    def __init__(self, model_path: Path = MODEL_PATH, metrics_path: Path = METRICS_PATH) -> None:
        self.model_path = model_path
        self.metrics_path = metrics_path
        self.bundle: dict[str, Any] | None = None
        self.metrics: dict[str, Any] | None = None
        self._load()

    def _load(self) -> None:
        self.bundle = None
        self.metrics = None
        if self.model_path.exists():
            try:
                self.bundle = joblib.load(self.model_path)
            except Exception as exc:  # pragma: no cover - defensive startup guard
                logger.warning("Failed to load model artifact %s: %s", self.model_path, exc)
                self.bundle = None
        if self.metrics_path.exists():
            try:
                self.metrics = json.loads(self.metrics_path.read_text(encoding="utf-8"))
            except Exception as exc:  # pragma: no cover - defensive startup guard
                logger.warning("Failed to load metrics file %s: %s", self.metrics_path, exc)
                self.metrics = None

    def read_metrics_fresh(self) -> dict[str, Any]:
        """Read metrics.json straight from disk on every request (no caching)."""
        if not self.metrics_path.exists():
            raise FileNotFoundError(f"Metrics file not found: {self.metrics_path}")
        raw = self.metrics_path.read_text(encoding="utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("metrics.json must contain a JSON object")
        return data

    @property
    def source(self) -> str:
        return "live" if self.bundle is not None else "demo"

    def get_tto_summary(self) -> dict[str, Any]:
        """Return B04 TTO optimization metrics calculated from individual test steps (D8 always included)."""
        metrics_data = self.metrics or {}
        tto_metrics = metrics_data.get("tto_summary", {})
        baseline_ms = float(tto_metrics.get("baseline_ms", 310.0))

        steps = [
            {
                "step_id": "voh_vol_concurrent",
                "label": "VOH + VOL Concurrent Endpoint Loads (1 & 8 mA, 4 samples)",
                "raw_ms": 24.0,
                "net_ms": 24.0,
                "overlapped": False,
                "detail": "VOH 0.8 ms + VOL 0.7 ms settle, 0.1 ms 4-sample aperture across Group A & B",
            },
            {
                "step_id": "ldo_endpoints",
                "label": "LDO Endpoint Loads (0 & 100 mA, 4 samples)",
                "raw_ms": 10.0,
                "net_ms": 10.0,
                "overlapped": False,
                "detail": "2 × 4.5 ms settle wait (9.0 ms total) + 0.2 ms aperture + 0.8 ms setup",
            },
            {
                "step_id": "d8_pull_current",
                "label": "D8 Pull-Up/Pull-Down Current (25–100 µA, 8 pins)",
                "raw_ms": 3.6,
                "net_ms": 0.0,
                "overlapped": True,
                "detail": "3.6 ms run concurrently inside the 9.0 ms LDO settle wait (+0.0 ms net)",
            },
            {
                "step_id": "threshold_pass_fail",
                "label": "Input Threshold Pass/Fail (0.99 V / 2.31 V, 8 pins)",
                "raw_ms": 25.0,
                "net_ms": 25.0,
                "overlapped": False,
                "detail": "Dual-point pass/fail replacing 10 mV search",
            },
        ]
        optimized_ms = round(sum(float(s["net_ms"]) for s in steps), 2)
        saved_ms = round(baseline_ms - optimized_ms, 2)
        serialized_d8_ms = float(tto_metrics.get("serialized_d8_ms", 62.6))
        annual_volume = int(tto_metrics.get("annual_volume_units", 48_000_000))
        sites = int(tto_metrics.get("sites", 8))
        die_time_ms = float(tto_metrics.get("die_time_ms", 3750.0))
        tester_hours_saved = int(
            tto_metrics.get(
                "tester_hours_saved_per_year",
                round((saved_ms / 1000.0 / 3600.0) * annual_volume / sites),
            )
        )

        # Build settle comparison table directly from dataset verification if available
        settle_ver = metrics_data.get("settle_verification", [])
        if settle_ver:
            settle_comparison = [
                {
                    "parameter": f"{row['test_type']} Settle Wait",
                    "baseline": f"{row['baseline_ms']:.1f} ms",
                    "optimized": f"{row['optimized_ms']:.1f} ms",
                    "note": (
                        f"{row['earlier_gt_4mv']}/{row['non_slow_total']} exceed 4 mV at "
                        f"{row['earlier_ms']:.1f} ms; {row['optimized_gt_4mv']}/{row['non_slow_total']} at "
                        f"{row['optimized_ms']:.1f} ms"
                    ),
                }
                for row in settle_ver
            ]
            settle_comparison.append({
                "parameter": "Sample Averaging",
                "baseline": "16 samples",
                "optimized": "4 samples",
                "note": "0.25 mV noise (160× below tightest 40 mV margin)",
            })
        else:
            settle_comparison = [
                {"parameter": "VOH Settle Wait", "baseline": "2.0 ms", "optimized": "0.8 ms", "note": "Measured settle curve; 0.7 ms fails 2/750 > 4 mV"},
                {"parameter": "VOL Settle Wait", "baseline": "1.4 ms", "optimized": "0.7 ms", "note": "Measured settle curve; 0.6 ms fails 457/750 > 4 mV"},
                {"parameter": "LDO Settle Wait", "baseline": "10.0 ms", "optimized": "4.5 ms", "note": "Measured settle curve; 4.0 ms fails 2/375 > 4 mV"},
                {"parameter": "Sample Averaging", "baseline": "16 samples", "optimized": "4 samples", "note": "0.25 mV noise (160× below tightest 40 mV margin)"},
            ]

        # Build unique catches enriching dataset examples with program summary context
        ds_catches = {r["test"]: r for r in metrics_data.get("unique_catches_dataset", [])}
        unique_catches = []
        for test_name in ("VOL", "VOH", "LDO", "Thresholds"):
            prog = PROGRAM_SUMMARY_UNIQUE_CATCHES[test_name]
            ds = ds_catches.get(test_name)
            unique_catches.append({
                "test": test_name,
                "unique_catches": prog["unique_catches"],
                "total_fails": prog["total_fails"],
                "shared_fails": prog["shared_fails"],
                "dataset_unique_catches": ds["unique_catches"] if ds else None,
                "dataset_total_fails": ds["total_fails"] if ds else None,
                "example_ecid": ds["example_ecid"] if ds else None,
                "example_detail": ds["example_detail"] if ds else None,
                "trimmable": False,
                "why_example": prog["why_example"],
                "note": f"{prog['unique_catches']} unique of {prog['total_fails']} fails — retained",
            })

        # D7-D11 coverage directly from dataset metrics (or clean fallback)
        coverage_d7_d11 = metrics_data.get("coverage_d7_d11", [])
        if not coverage_d7_d11:
            coverage_d7_d11 = [
                {
                    "id": "D7",
                    "name": "Input Hysteresis",
                    "status": "Excluded (WS1 Default)",
                    "insertion": "WS1 (25 °C)",
                    "limit_text": "≥ 0.200 V",
                    "total_fails": 14,
                    "unique_catches": 14,
                    "dataset_dice": 2800,
                    "example_ecid": None,
                    "example_value": None,
                    "purpose": "Noisy/flickering input switching when rising vs. falling threshold gap is too small.",
                    "time_impact": "Adds WS1 time (extra rising + falling checks per pin). Excluded from default PHASE_3_PLUS_D8 target because it is optional in the spec and lacks measured ms cost, Final Test (FT) coverage confirmation, and real-silicon DPPM data — tracked for future sign-off.",
                },
                {
                    "id": "D8",
                    "name": "Pull-Up / Pull-Down Current",
                    "status": "Included in WS1",
                    "insertion": "WS1 (25 °C)",
                    "limit_text": "25.0–100.0 µA",
                    "total_fails": 14,
                    "unique_catches": 14,
                    "dataset_dice": 2800,
                    "example_ecid": None,
                    "example_value": None,
                    "purpose": "Floating I/O pins from missing/bad internal pull resistors.",
                    "time_impact": "3.6 ms raw — 0.0 ms net (overlapped inside LDO's 9.0 ms settle wait; 62.6 ms total if serialized). Explicitly required in the recommended PHASE_3_PLUS_D8 WS1 target.",
                },
                {
                    "id": "D9",
                    "name": "Each Drive Strength",
                    "status": "Excluded (WS1 Default)",
                    "insertion": "WS1 (25 °C)",
                    "limit_text": "≥ 0.000 V",
                    "total_fails": 15,
                    "unique_catches": 13,
                    "dataset_dice": 2800,
                    "example_ecid": None,
                    "example_value": None,
                    "purpose": "Output voltage margin failures in non-default programmable drive modes.",
                    "time_impact": "Adds WS1 time (repeats VOH/VOL checks per extra drive mode). Excluded from default PHASE_3_PLUS_D8 target because it is optional in the spec and awaits FT coverage + real-silicon DPPM/ms sign-off — tracked for future sign-off.",
                },
                {
                    "id": "D10",
                    "name": "LDO Line Regulation",
                    "status": "Excluded (WS1 Default)",
                    "insertion": "WS1 (25 °C)",
                    "limit_text": "≤ 5.0 mV/V",
                    "total_fails": 14,
                    "unique_catches": 13,
                    "dataset_dice": 2800,
                    "example_ecid": None,
                    "example_value": None,
                    "purpose": "LDO output drift when input supply voltage steps up or down.",
                    "time_impact": "Adds WS1 time (supply step + extra LDO re-settle wait). Excluded from default PHASE_3_PLUS_D8 target because it is optional in the spec and awaits FT coverage + real-silicon DPPM/ms sign-off — tracked for future sign-off.",
                },
                {
                    "id": "D11",
                    "name": "LDO at Hot",
                    "status": "Deferred to WS2 (Hot)",
                    "insertion": "WS2 (Hot)",
                    "limit_text": "1.764–1.836 V",
                    "total_fails": 14,
                    "unique_catches": 13,
                    "dataset_dice": 2800,
                    "example_ecid": None,
                    "example_value": None,
                    "purpose": "LDO regulation failures under high-temperature leakage and droop.",
                    "time_impact": "0.0 ms WS1 impact — not skipped, just out of scope for 25 °C WS1; belongs in the hot wafer-sort stage (WS2).",
                },
            ]

        return {
            "status": "ok",
            "source": self.source,
            "block_id": "dc_parametric",
            "b04_block_code": "B04",
            "baseline_ms": baseline_ms,
            "optimized_ms": optimized_ms,
            "saved_ms": saved_ms,
            "reduction_pct": round(100.0 * saved_ms / baseline_ms, 2),
            "escape_risk_ppm": float(tto_metrics.get("escape_risk_ppm", 0.0)),
            "test_escapes": int(tto_metrics.get("test_escapes", 0)),
            "test_dies_count": int(tto_metrics.get("test_dies_count", 561)),
            "d8_enabled": True,
            "d8_raw_ms": float(tto_metrics.get("d8_raw_ms", 3.6)),
            "d8_net_ms": float(tto_metrics.get("d8_net_ms", 0.0)),
            "hardware_assumptions": [
                "Separate digital PMU resources for DOUT0..7 (D8) and DPS01 for LDO1_OUT",
                "Independent GND_LDO return isolating LDO from digital ground bounce",
                "D8 pull-current switching (≤100 µA) induces <4 mV coupling on LDO1_OUT",
            ],
            "optimization_steps": [
                {
                    "step": 0,
                    "label": "Baseline",
                    "time_ms": baseline_ms,
                    "delta_ms": 0.0,
                    "summary": "Fixed worst-case waits, 16-sample averaging, 3 load points, 10 mV threshold sweep, sequential VOH/VOL.",
                },
                {
                    "step": 1,
                    "label": "Phase 1",
                    "time_ms": float(tto_metrics.get("phase_progression_ms", {}).get("phase1_settle_samples", 119.0)),
                    "delta_ms": round(
                        float(tto_metrics.get("phase_progression_ms", {}).get("phase1_settle_samples", 119.0)) - baseline_ms, 1
                    ),
                    "summary": "Shorter measured settle waits, 4-sample averaging, slow-settle gate, and 2-point threshold pass/fail.",
                },
                {
                    "step": 2,
                    "label": "Phase 2",
                    "time_ms": float(tto_metrics.get("phase_progression_ms", {}).get("phase2_endpoint_loads", 81.0)),
                    "delta_ms": round(
                        float(tto_metrics.get("phase_progression_ms", {}).get("phase2_endpoint_loads", 81.0))
                        - float(tto_metrics.get("phase_progression_ms", {}).get("phase1_settle_samples", 119.0)),
                        1,
                    ),
                    "summary": "Drop redundant middle loads (4 mA and LDO 50 mA); keep end-point loads only (1 & 8 mA; 0 & 100 mA).",
                },
                {
                    "step": 3,
                    "label": "Phase 3",
                    "time_ms": optimized_ms,
                    "delta_ms": round(
                        optimized_ms - float(tto_metrics.get("phase_progression_ms", {}).get("phase2_endpoint_loads", 81.0)), 1
                    ),
                    "summary": "Run VOH & VOL in parallel (ground bounce < 2 mV) and overlap D8 inside LDO's settle wait.",
                },
            ],
            "settle_comparison": settle_comparison,
            "business_impact": {
                "tester_hours_saved_per_year": tester_hours_saved,
                "annual_volume_units": annual_volume,
                "sites": sites,
                "die_time_ms": die_time_ms,
                "b04_share_of_die_pct": round(100.0 * baseline_ms / die_time_ms, 1),
                "serialized_d8_ms": serialized_d8_ms,
            },
            "fault_model": {
                "model": "driver = Ron + offset",
                "explanation": (
                    "A driver defect adds resistance and offset across every load — worst at 8 mA — "
                    "so no defect fails 4 mA alone."
                ),
                "datasheet_dependency": (
                    "Confirming a separate light-load CMOS limit decides whether VOH/VOL use 2 load points (1 & 8 mA) or 1 (8 mA)."
                ),
            },
            "midpoint_proof": metrics_data.get("midpoint_proof", []),
            "unique_catches": unique_catches,
            "coverage_gaps": coverage_d7_d11,
            "test_steps": steps,
            "accuracy_budget_mv": float(tto_metrics.get("accuracy_budget_mv", ACCURACY_BUDGET_MV)),
            "ground_bounce_limit_mv": float(tto_metrics.get("ground_bounce_limit_mv", GROUND_BOUNCE_LIMIT_MV)),
            "model_metrics": self.metrics,
        }

    def analyze_waveform(self, payload: Mapping[str, object]) -> dict[str, Any]:
        """Run Stage 1 slow-settle gate and Stage 2 residual prediction; decide pass/fail on measured values only."""
        row = build_single_waveform_row(payload)
        w_last = float(row["W_LAST_V"].iloc[0])
        test_type = str(row["TEST_TYPE"].iloc[0])

        if self.bundle is not None:
            p_slow = float(self.bundle["stage1_slow_settle_gate"].predict_proba(row)[0, 1])
            slow_flag = p_slow >= float(self.bundle["stage1_threshold"])
            residual_mv = float(self.bundle["stage2_residual_regressor"].predict(row)[0])
        else:
            # Deterministic offline fallback using tail slope
            abs_delta_mv = float(row["ABS_DELTA_LAST_1_MV"].iloc[0])
            slow_flag = abs_delta_mv > 2.5
            p_slow = 0.99 if slow_flag else 0.01
            residual_mv = float(row["DELTA_LAST_1_MV"].iloc[0]) * 1.5

        predicted_settled_v = w_last + (residual_mv / 1000.0)
        raw_measured_settled = payload.get("measured_settled_v")
        measured_settled_v = float(raw_measured_settled) if raw_measured_settled is not None else None

        if slow_flag:
            if measured_settled_v is not None:
                measured_eval_v: float | None = measured_settled_v
                spec_pass: bool | None = check_spec_pass(test_type, measured_settled_v)
                result = "PASS" if spec_pass else "FAIL"
            else:
                measured_eval_v = None
                spec_pass = None
                result = "NEEDS FULL WAIT"
        else:
            measured_eval_v = w_last
            spec_pass = check_spec_pass(test_type, w_last)
            result = "PASS" if spec_pass else "FAIL"

        load_setpoint_ma = float(row["LOAD_SETPOINT_MA"].iloc[0])
        datasheet_cmos = bool(payload.get("datasheet_light_load_cmos_limit", True))
        load_assessment = evaluate_phase2_load_point(
            test_type,
            load_setpoint_ma,
            datasheet_light_load_cmos_limit=datasheet_cmos,
        )

        return {
            "status": "ok",
            "source": self.source,
            "test_type": test_type,
            "w_last_v": round(w_last, 6),
            "measured_eval_v": round(measured_eval_v, 6) if measured_eval_v is not None else None,
            "predicted_residual_mv": round(residual_mv, 4),
            "predicted_settled_v": round(predicted_settled_v, 6),
            "slow_settle_prob": round(p_slow, 4),
            "extend_settle_wait": bool(slow_flag),
            "spec_pass": spec_pass,
            "result": result,
            "load_point_assessment": load_assessment,
        }

    def analyze_threshold(self, payload: Mapping[str, object]) -> dict[str, Any]:
        """Evaluate Phase 1 dual-point input threshold pass/fail (0.99 V VIL / 2.31 V VIH)."""
        vt_fall_raw = payload.get("vt_fall_v")
        vt_rise_raw = payload.get("vt_rise_v")
        pass_0v99_raw = payload.get("pass_at_0v99")
        pass_2v31_raw = payload.get("pass_at_2v31")

        res = check_threshold_pass(
            vt_fall_v=float(vt_fall_raw) if vt_fall_raw is not None else None,
            vt_rise_v=float(vt_rise_raw) if vt_rise_raw is not None else None,
            pass_at_0v99=bool(pass_0v99_raw) if pass_0v99_raw is not None else None,
            pass_at_2v31=bool(pass_2v31_raw) if pass_2v31_raw is not None else None,
        )
        return {
            "status": "ok",
            "source": self.source,
            "pin_id": str(payload.get("pin_id", "DOUT0")),
            "mode": "2-point pass/fail (replaces 10 mV search)",
            "step_time_ms": 25.0,
            **res,
        }

    def analyze_ground_bounce(self, payload: Mapping[str, object]) -> dict[str, Any]:
        """Run Stage 3 Phase 3 VOL ground-bounce shift and >2.0 mV risk screening."""
        row = build_single_ground_bounce_row(payload)
        if self.bundle is not None:
            p_risk = float(self.bundle["stage3_gb_risk_classifier"].predict_proba(row)[0, 1])
            high_risk = p_risk >= float(self.bundle["stage3_threshold"])
            shift_mv = float(self.bundle["stage3_gb_shift_regressor"].predict(row)[0])
        else:
            # Deterministic offline fallback using contact resistance & radius
            r_norm = float(row["R_NORM"].iloc[0])
            rc = float(row["CONTACT_RES_OHM"].iloc[0])
            shift_mv = 0.65 + 0.35 * r_norm + 0.5 * max(0.0, rc - 0.45)
            high_risk = shift_mv > GROUND_BOUNCE_LIMIT_MV
            p_risk = 0.95 if high_risk else 0.05

        return {
            "status": "ok",
            "source": self.source,
            "predicted_gb_shift_mv": round(shift_mv, 4),
            "gb_risk_prob": round(p_risk, 4),
            "concurrent_allowed": not bool(high_risk),
            "ground_bounce_limit_mv": GROUND_BOUNCE_LIMIT_MV,
        }

    def analyze_batch(self, parsed_rows: list[Mapping[str, object]]) -> dict[str, Any]:
        """Run Stage 1/2/3 inference on validated batch rows using the same saved models (no retraining)."""
        results: list[dict[str, Any]] = []
        warnings_list: list[str] = []
        seen_keys: set[tuple[str, str, str]] = set()
        pass_count = 0
        fail_count = 0
        needs_full_wait_count = 0
        slow_settle_count = 0
        gb_evaluated_count = 0
        gb_risk_count = 0

        ref_errors_mv: list[float] = []
        ref_dies: set[str] = set()
        escape_dies: set[str] = set()

        for row in parsed_rows:
            test_type = str(row["test_type"]).upper()
            die_id = str(row["die"])
            pin_id = str(row["pin_id"])
            dup_key = (die_id, pin_id, test_type)
            if dup_key in seen_keys:
                warnings_list.append(
                    f"Row {row['row_num']}: duplicate entry for ({die_id}, {pin_id}, {test_type})."
                )
            seen_keys.add(dup_key)

            golden_v = row.get("golden_value_v")
            golden_pass = row.get("golden_pass")

            if test_type == "THRESHOLD":
                th_res = self.analyze_threshold(row)
                result_str = str(th_res["result"])
                if result_str == "PASS":
                    pass_count += 1
                else:
                    fail_count += 1
                if result_str == "PASS" and golden_pass is False:
                    escape_dies.add(die_id)
                if golden_v is not None or golden_pass is not None:
                    ref_dies.add(die_id)

                results.append({
                    "row_num": row["row_num"],
                    "die": die_id,
                    "wafer": str(row["wafer"]),
                    "test": "THRESHOLD",
                    "pin": pin_id,
                    "measured_v": None,
                    "measured_eval_v": None,
                    "vt_fall_v": th_res["vt_fall_v"],
                    "vt_rise_v": th_res["vt_rise_v"],
                    "predicted_settled_v": None,
                    "slow_settle_prob": 0.0,
                    "extend_settle_wait": False,
                    "ground_bounce_flag": "N/A (2-pt pass/fail)",
                    "predicted_gb_shift_mv": None,
                    "result": result_str,
                })
                continue

            wf_res = self.analyze_waveform(row)
            raw_samples = row.get("raw_samples_v")

            if raw_samples is not None and test_type == "VOL":
                gb_res = self.analyze_ground_bounce(row)
                gb_evaluated_count += 1
                if gb_res["concurrent_allowed"]:
                    gb_flag = "CONCURRENT ALLOWED"
                else:
                    gb_flag = "SERIALIZE VOL (>2 mV)"
                    gb_risk_count += 1
                gb_shift_mv = gb_res["predicted_gb_shift_mv"]
            else:
                gb_flag = "Not evaluated"
                gb_shift_mv = None

            result_str = str(wf_res["result"])
            if result_str == "PASS":
                pass_count += 1
            elif result_str == "FAIL":
                fail_count += 1
            else:
                needs_full_wait_count += 1

            if wf_res["extend_settle_wait"]:
                slow_settle_count += 1

            measured_eval_v = wf_res["measured_eval_v"]

            if golden_v is not None or golden_pass is not None:
                ref_dies.add(die_id)
                if golden_v is not None and measured_eval_v is not None:
                    ref_errors_mv.append(abs(float(measured_eval_v) - float(golden_v)) * 1000.0)
                if result_str == "PASS" and golden_pass is False:
                    escape_dies.add(die_id)

            results.append({
                "row_num": row["row_num"],
                "die": die_id,
                "wafer": str(row["wafer"]),
                "test": test_type,
                "pin": pin_id,
                "measured_v": measured_eval_v if measured_eval_v is not None else wf_res["w_last_v"],
                "measured_eval_v": measured_eval_v,
                "vt_fall_v": None,
                "vt_rise_v": None,
                "predicted_settled_v": wf_res["predicted_settled_v"],
                "slow_settle_prob": wf_res["slow_settle_prob"],
                "extend_settle_wait": wf_res["extend_settle_wait"],
                "ground_bounce_flag": gb_flag,
                "predicted_gb_shift_mv": gb_shift_mv,
                "result": result_str,
            })

        has_ref = len(ref_dies) > 0
        max_err_mv = round(max(ref_errors_mv), 4) if ref_errors_mv else None
        return {
            "status": "ok",
            "source": self.source,
            "warnings": warnings_list,
            "summary": {
                "total_rows": len(results),
                "pass_count": pass_count,
                "fail_count": fail_count,
                "needs_full_wait_count": needs_full_wait_count,
                "slow_settle_count": slow_settle_count,
                "gb_evaluated_count": gb_evaluated_count,
                "gb_risk_count": gb_risk_count,
            },
            "validation": {
                "has_reference_data": has_ref,
                "reference_dies_count": len(ref_dies),
                "escapes_count": len(escape_dies),
                "max_error_mv": max_err_mv,
                "accuracy_budget_mv": ACCURACY_BUDGET_MV,
                "within_4mv_budget": (max_err_mv <= ACCURACY_BUDGET_MV) if max_err_mv is not None else None,
            },
            "rows": results,
        }
