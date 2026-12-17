"""Automated tests for Step 1 FastAPI backend (dashboard_api)."""

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dashboard_api import create_app


def test_dashboard_api_endpoints_against_dataset() -> None:
    client = TestClient(create_app(Path("dataset")))

    # 1. Health
    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    # 2. STIL rankings (Production vs Characterization)
    r_prod = client.get("/api/rankings/stil?mode=PRODUCTION&alpha=1.0&beta=1.0")
    assert r_prod.status_code == 200
    prod_data = r_prod.json()
    assert prod_data["dies_included"] == 50
    assert prod_data["total_items"] == 10
    # Verify M6 consistency
    m6_prod = json.loads(Path("dataset/ranking_production.json").read_text())
    assert prod_data["items"][0]["entity_id"] == m6_prod["stil_file_rankings"][0]["entity_id"]
    assert prod_data["items"][0]["failures"] == m6_prod["stil_file_rankings"][0]["failures"]

    # 3. Smoothing & max_dies
    r_max10 = client.get("/api/rankings/stil?mode=PRODUCTION&alpha=2.0&beta=2.0&max_dies=10")
    assert r_max10.status_code == 200
    assert r_max10.json()["dies_included"] == 10

    # 4. Pattern rankings with pattern_type filter
    r_pat = client.get("/api/rankings/patterns?mode=CHARACTERIZATION&pattern_type=TRANSITION&limit=20")
    assert r_pat.status_code == 200
    assert r_pat.json()["total_items"] == 20
    assert all(i["entity_id"].startswith("pat_synth_tr_") for i in r_pat.json()["items"])

    # 4b. Pattern rankings filtered by stil_file (Production: failing + zero-failure)
    r_stil_pat = client.get("/api/rankings/patterns?mode=PRODUCTION&stil_file=STIL_003.stil&limit=200")
    assert r_stil_pat.status_code == 200
    stil_items = r_stil_pat.json()["items"]
    assert len(stil_items) == 200
    failing = [i for i in stil_items if i["failures"] > 0]
    zero_fail = [i for i in stil_items if i["failures"] == 0]
    assert stil_items[: len(failing)] == failing
    assert all(
        failing[i]["raw_failure_rate"] >= failing[i + 1]["raw_failure_rate"]
        for i in range(len(failing) - 1)
    )
    assert len(zero_fail) > 0

    # 4c. Zero-failure STIL file preserves original order
    r_zero = client.get("/api/rankings/patterns?mode=PRODUCTION&stil_file=STIL_002.stil&max_dies=1&limit=200")
    assert r_zero.status_code == 200
    assert len(r_zero.json()["items"]) == 200

    # 5. Defect-count ranking
    r_def = client.get("/api/rankings/defect-count?mode=CHARACTERIZATION&entity_type=STIL_FILE")
    assert r_def.status_code == 200
    assert r_def.json()["items"][0]["failures"] >= r_def.json()["items"][1]["failures"]

    # 6. Die summary (PASS/FAIL/UNKNOWN)
    r_dies = client.get("/api/dies/summary?mode=PRODUCTION")
    assert r_dies.status_code == 200
    dies = r_dies.json()["dies"]
    assert len(dies) == 50
    assert sum(d["fail_count"] for d in dies) == 30
    assert sum(d["unknown_count"] for d in dies) == 49423
