"""Automated verification suite for the DC Parametric (B04) ML Agent."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient

from dc_parametric.app import MAX_BATCH_CSV_BYTES, app
from dc_parametric.features import check_spec_pass, extract_early_waveform_stats
from dc_parametric.predictor import ARTIFACTS_DIR, B04Predictor


class TestDCParametricAgent(unittest.TestCase):
    def test_artifact_size_under_10mb(self) -> None:
        model_path = ARTIFACTS_DIR / "b04_models.joblib"
        self.assertTrue(model_path.exists(), "b04_models.joblib missing")
        size_mb = model_path.stat().st_size / (1024.0 * 1024.0)
        self.assertLess(size_mb, 10.0)

    def test_saved_metrics_contract_and_guardrails(self) -> None:
        metrics_path = ARTIFACTS_DIR / "metrics.json"
        self.assertTrue(metrics_path.exists(), "metrics.json missing")
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))

        tto = metrics["tto_summary"]
        for key in (
            "baseline_ms",
            "optimized_ms",
            "saved_ms",
            "reduction_pct",
            "d8_enabled",
            "serialized_d8_ms",
            "accuracy_budget_mv",
            "ground_bounce_limit_mv",
            "test_escapes",
            "test_dies_count",
            "phase_progression_ms",
        ):
            self.assertIn(key, tto, f"Missing tto_summary.{key}")
        self.assertTrue(tto["d8_enabled"])

        s1 = metrics["stage1_slow_settle_gate"]
        self.assertEqual(s1["test_f1"], 1.0)
        self.assertIn("test_roc_auc", s1)

        s2 = metrics["stage2_settle_residual"]
        self.assertLess(s2["non_slow_settle_max_mv"], 4.0)
        for key in ("test_mae_mv", "slow_settle_mae_mv", "slow_settle_max_mv"):
            self.assertIn(key, s2)

        s3 = metrics["stage3_ground_bounce"]
        for key in (
            "test_roc_auc",
            "test_pr_auc",
            "test_f1",
            "shift_test_mae_mv",
            "shift_test_mean_mv",
            "shift_test_max_mv",
            "shift_test_exceedances",
            "shift_test_rows",
        ):
            self.assertIn(key, s3)

        self.assertEqual(len(metrics["coverage_d7_d11"]), 5)
        self.assertEqual(len(metrics["unique_catches_dataset"]), 4)
        self.assertEqual(len(metrics["midpoint_proof"]), 3)
        self.assertEqual(len(metrics["settle_verification"]), 3)

    def test_api_metrics_reads_fresh_from_disk(self) -> None:
        client = TestClient(app)
        res = client.get("/api/metrics")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["tto_summary"]["baseline_ms"], 310.0)
        self.assertEqual(data["tto_summary"]["optimized_ms"], 59.0)
        self.assertEqual(len(data["coverage_d7_d11"]), 5)

        # Verify read_metrics_fresh reflects on-disk updates immediately
        with tempfile.TemporaryDirectory() as td:
            mpath = Path(td) / "metrics.json"
            mpath.write_text(json.dumps({"v": 1}), encoding="utf-8")
            p = B04Predictor(model_path=Path(td) / "none.joblib", metrics_path=mpath)
            self.assertEqual(p.read_metrics_fresh()["v"], 1)
            mpath.write_text(json.dumps({"v": 2}), encoding="utf-8")
            self.assertEqual(p.read_metrics_fresh()["v"], 2)

    def test_waveform_extractor_ignores_post_phase1_points(self) -> None:
        base_pts = [1.78, 1.15, 0.78, 0.57, 0.44, 0.37, 0.31, 0.28, 0.274, 0.271]
        clean = extract_early_waveform_stats("VOL", base_pts + [0.271] * 10)
        corrupted = extract_early_waveform_stats("VOL", base_pts + [9.999] * 10)
        self.assertEqual(clean, corrupted)

    def test_exact_spec_boundaries(self) -> None:
        self.assertTrue(check_spec_pass("VOH", 2.400))
        self.assertFalse(check_spec_pass("VOH", 2.3999))
        self.assertTrue(check_spec_pass("VOL", 0.400))
        self.assertFalse(check_spec_pass("VOL", 0.4001))
        self.assertTrue(check_spec_pass("LDO", 1.764))
        self.assertTrue(check_spec_pass("LDO", 1.836))
        self.assertFalse(check_spec_pass("LDO", 1.7639))
        self.assertFalse(check_spec_pass("LDO", 1.8361))

    def test_offline_demo_fallback_all_modes(self) -> None:
        demo = B04Predictor(
            model_path=Path("nonexistent_model.joblib"),
            metrics_path=Path("nonexistent_metrics.json"),
        )
        self.assertEqual(demo.source, "demo")
        tto = demo.get_tto_summary()
        self.assertEqual(tto["status"], "ok")
        self.assertEqual(tto["optimized_ms"], 59.0)
        self.assertEqual(tto["saved_ms"], 251.0)
        res = demo.analyze_waveform({
            "test_type": "VOH",
            "waveform_points_v": [1.31, 1.82, 2.10, 2.27, 2.36, 2.41, 2.46, 2.477, 2.482, 2.484, 2.484],
        })
        self.assertEqual(res["source"], "demo")
        self.assertTrue(res["spec_pass"])

        gb = demo.analyze_ground_bounce({
            "raw_samples_v": [0.20, 0.201, 0.199, 0.20],
            "r_norm": 0.95,
            "contact_res_ohm": 2.5,
        })
        self.assertEqual(gb["source"], "demo")
        self.assertFalse(gb["concurrent_allowed"])

        batch = demo.analyze_batch([
            {
                "row_num": 1,
                "die": "D1",
                "wafer": "1",
                "test_type": "VOL",
                "pin_id": "DOUT0",
                "waveform_points_v": [0.34, 0.285, 0.248, 0.226, 0.214, 0.207, 0.203, 0.201, 0.200, 0.1995],
                "raw_samples_v": [0.199, 0.200, 0.199, 0.1995],
            }
        ])
        self.assertEqual(batch["source"], "demo")
        self.assertEqual(batch["summary"]["total_rows"], 1)

    def test_fastapi_endpoints_security_and_cors(self) -> None:
        client = TestClient(app)

        h = client.get("/health")
        self.assertEqual(h.status_code, 200)
        self.assertEqual(h.json()["status"], "ok")
        self.assertEqual(h.json()["agent"], "dc_parametric")
        self.assertIn("model_source", h.json())
        self.assertIn("frame-ancestors", h.headers.get("content-security-policy", ""))

        # Approved origin allowed; unauthorized origin rejected
        ok_cors = client.get("/health", headers={"Origin": "http://127.0.0.1:3000"})
        self.assertEqual(ok_cors.headers.get("access-control-allow-origin"), "http://127.0.0.1:3000")
        bad_cors = client.get("/health", headers={"Origin": "https://evil.example"})
        self.assertIsNone(bad_cors.headers.get("access-control-allow-origin"))

        tto = client.get("/api/tto/optimization")
        self.assertEqual(tto.status_code, 200)
        body = tto.json()
        self.assertEqual(body["block_id"], "dc_parametric")
        self.assertEqual(body["source"], "live")
        self.assertEqual(body["baseline_ms"], 310.0)
        self.assertEqual(body["optimized_ms"], 59.0)
        self.assertEqual(body["saved_ms"], 251.0)

        # VOL and LDO live inference
        vol_res = client.post(
            "/api/analyze",
            json={
                "mode": "waveform",
                "waveform": {
                    "test_type": "VOL",
                    "waveform_points_v": [0.34, 0.285, 0.248, 0.226, 0.214, 0.207, 0.203, 0.201, 0.200, 0.1995],
                },
            },
        )
        self.assertEqual(vol_res.status_code, 200)
        self.assertEqual(vol_res.json()["source"], "live")
        self.assertTrue(vol_res.json()["spec_pass"])

        ldo_res = client.post(
            "/api/analyze",
            json={
                "mode": "waveform",
                "waveform": {
                    "test_type": "LDO",
                    "waveform_points_v": [1.72, 1.758, 1.779, 1.791, 1.797, 1.800, 1.802, 1.803, 1.8035, 1.8038, 1.804, 1.8041],
                    "load_setpoint_ma": 100.0,
                },
            },
        )
        self.assertEqual(ldo_res.status_code, 200)
        self.assertEqual(ldo_res.json()["source"], "live")
        self.assertTrue(ldo_res.json()["spec_pass"])

        gb_res = client.post(
            "/api/analyze",
            json={
                "mode": "ground_bounce",
                "ground_bounce": {
                    "raw_samples_v": [0.271, 0.2712, 0.2709, 0.2711],
                    "load_setpoint_ma": 8.0,
                    "r_norm": 0.4,
                    "contact_res_ohm": 0.45,
                },
            },
        )
        self.assertEqual(gb_res.status_code, 200)
        self.assertEqual(gb_res.json()["source"], "live")
        self.assertIn("concurrent_allowed", gb_res.json())

    def test_negative_api_payload_validation(self) -> None:
        client = TestClient(app)

        # Missing threshold inputs -> 422 (never 500!)
        r_th = client.post("/api/analyze", json={"mode": "threshold", "threshold": {"pin_id": "DOUT0"}})
        self.assertEqual(r_th.status_code, 422)

        # Missing mode payload -> 422 (never 200!)
        r_missing = client.post("/api/analyze", json={"mode": "waveform"})
        self.assertEqual(r_missing.status_code, 422)

        # Too-short waveform for VOH (10 instead of 11) -> 422
        r_short = client.post(
            "/api/analyze",
            json={"mode": "waveform", "waveform": {"test_type": "VOH", "waveform_points_v": [2.8] * 10}},
        )
        self.assertEqual(r_short.status_code, 422)

        # Out-of-range voltage -> 422
        r_oor = client.post(
            "/api/analyze",
            json={"mode": "waveform", "waveform": {"test_type": "VOL", "waveform_points_v": [999.0] * 10}},
        )
        self.assertEqual(r_oor.status_code, 422)

        # More than 4 raw samples -> 422 (no silent truncation)
        r_gb = client.post(
            "/api/analyze",
            json={"mode": "ground_bounce", "ground_bounce": {"raw_samples_v": [0.2] * 6}},
        )
        self.assertEqual(r_gb.status_code, 422)

        # Non-UTF8 CSV -> 400
        r_utf8 = client.post(
            "/api/batch/analyze",
            files={"file": ("bad.csv", b"\xff\xfe\x00", "text/csv")},
        )
        self.assertEqual(r_utf8.status_code, 400)

        # Oversized CSV -> 413
        r_big = client.post(
            "/api/batch/analyze",
            files={"file": ("big.csv", b"a" * (MAX_BATCH_CSV_BYTES + 10), "text/csv")},
        )
        self.assertEqual(r_big.status_code, 413)

    def test_d8_always_included_and_calculated_from_steps(self) -> None:
        client = TestClient(app)
        tto = client.get("/api/tto/optimization").json()
        self.assertTrue(tto["d8_enabled"])
        self.assertEqual(tto["d8_raw_ms"], 3.6)
        self.assertEqual(tto["d8_net_ms"], 0.0)
        steps_total = round(sum(s["net_ms"] for s in tto["test_steps"]), 2)
        self.assertEqual(steps_total, tto["optimized_ms"])
        self.assertEqual(tto["optimized_ms"], 59.0)

    def test_pass_fail_on_measured_values_only(self) -> None:
        client = TestClient(app)
        fast_fail = client.post(
            "/api/analyze",
            json={
                "mode": "waveform",
                "waveform": {
                    "test_type": "VOH",
                    "waveform_points_v": [
                        1.30, 1.80, 2.08, 2.24, 2.33, 2.37, 2.385, 2.392, 2.396, 2.398, 2.399
                    ],
                },
            },
        ).json()
        self.assertFalse(fast_fail["extend_settle_wait"])
        self.assertEqual(fast_fail["result"], "FAIL")
        self.assertFalse(fast_fail["spec_pass"])

        slow_pts = [2.62, 2.71, 2.775, 2.82, 2.852, 2.875, 2.892, 2.904, 2.913, 2.919, 2.965]
        slow_wait = client.post(
            "/api/analyze",
            json={
                "mode": "waveform",
                "waveform": {"test_type": "VOH", "waveform_points_v": slow_pts, "contact_res_ohm": 1.65, "r_norm": 0.88},
            },
        ).json()
        self.assertTrue(slow_wait["extend_settle_wait"])
        self.assertEqual(slow_wait["result"], "NEEDS FULL WAIT")
        self.assertIsNone(slow_wait["spec_pass"])

        slow_measured = client.post(
            "/api/analyze",
            json={
                "mode": "waveform",
                "waveform": {
                    "test_type": "VOH",
                    "waveform_points_v": slow_pts,
                    "contact_res_ohm": 1.65,
                    "r_norm": 0.88,
                    "measured_settled_v": 2.950,
                },
            },
        ).json()
        self.assertTrue(slow_measured["extend_settle_wait"])
        self.assertEqual(slow_measured["result"], "PASS")
        self.assertTrue(slow_measured["spec_pass"])

    def test_batch_template_threshold_only_duplicates_and_escape_detection(self) -> None:
        client = TestClient(app)
        tpl = client.get("/api/batch/template")
        self.assertEqual(tpl.status_code, 200)
        self.assertIn("VT_FALL_V,VT_RISE_V", tpl.text)

        # Valid template now includes VOH, VOL, LDO, AND THRESHOLD (4 rows)
        res = client.post(
            "/api/batch/analyze",
            files={"file": ("template.csv", tpl.content, "text/csv")},
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["summary"]["total_rows"], 4)
        self.assertEqual(body["rows"][0]["ground_bounce_flag"], "Not evaluated")
        self.assertNotEqual(body["rows"][1]["ground_bounce_flag"], "Not evaluated")
        self.assertEqual(body["rows"][3]["test"], "THRESHOLD")
        self.assertEqual(body["rows"][3]["vt_fall_v"], 1.12)
        self.assertIsNone(body["rows"][3]["predicted_settled_v"])

        # THRESHOLD-only CSV without waveform columns succeeds
        th_only = (
            "DIE,WAFER,TEST_TYPE,PIN_ID,VT_FALL_V,VT_RISE_V\n"
            "D1,1,THRESHOLD,DOUT0,1.10,1.50\n"
        )
        r_th_only = client.post(
            "/api/batch/analyze",
            files={"file": ("th.csv", th_only.encode("utf-8"), "text/csv")},
        )
        self.assertEqual(r_th_only.status_code, 200)
        self.assertEqual(r_th_only.json()["summary"]["pass_count"], 1)

        # Escape detection + duplicate warning + anti-leakage extra W15_V column
        esc_csv = (
            "DIE,WAFER,TEST_TYPE,PIN_ID,W01_V,W02_V,W03_V,W04_V,W05_V,W06_V,W07_V,W08_V,W09_V,W10_V,W11_V,W15_V,GOLDEN_PASS_FAIL\n"
            "ESC1,1,VOH,DOUT0,2.812,2.868,2.899,2.915,2.922,2.926,2.928,2.929,2.930,2.9305,2.9308,9.999,FAIL\n"
            "ESC1,1,VOH,DOUT0,2.812,2.868,2.899,2.915,2.922,2.926,2.928,2.929,2.930,2.9305,2.9308,0.001,FAIL\n"
        )
        r_esc = client.post(
            "/api/batch/analyze",
            files={"file": ("esc.csv", esc_csv.encode("utf-8"), "text/csv")},
        )
        self.assertEqual(r_esc.status_code, 200)
        esc_body = r_esc.json()
        self.assertEqual(esc_body["validation"]["escapes_count"], 1)
        self.assertEqual(len(esc_body["warnings"]), 1)
        self.assertEqual(esc_body["rows"][0]["predicted_settled_v"], esc_body["rows"][1]["predicted_settled_v"])

    def test_threshold_pass_fail_and_phase2_load_assessment(self) -> None:
        client = TestClient(app)
        th_pass = client.post(
            "/api/analyze",
            json={"mode": "threshold", "threshold": {"pin_id": "DOUT0", "vt_fall_v": 1.12, "vt_rise_v": 1.52}},
        )
        self.assertEqual(th_pass.status_code, 200)
        self.assertEqual(th_pass.json()["result"], "PASS")

        th_fail = client.post(
            "/api/analyze",
            json={"mode": "threshold", "threshold": {"pin_id": "DOUT1", "vt_fall_v": 0.95, "vt_rise_v": 1.52}},
        )
        self.assertEqual(th_fail.status_code, 200)
        self.assertEqual(th_fail.json()["result"], "FAIL")

        wf_mid = client.post(
            "/api/analyze",
            json={
                "mode": "waveform",
                "waveform": {
                    "test_type": "VOH",
                    "waveform_points_v": [
                        1.315, 1.817, 2.103, 2.268, 2.361, 2.414, 2.461, 2.477, 2.483, 2.484, 2.484
                    ],
                    "load_setpoint_ma": 4.0,
                },
            },
        ).json()
        self.assertEqual(wf_mid["load_point_assessment"]["classification"], "redundant_midpoint")
        self.assertFalse(wf_mid["load_point_assessment"]["slope_prediction_allowed"])


if __name__ == "__main__":
    unittest.main()
