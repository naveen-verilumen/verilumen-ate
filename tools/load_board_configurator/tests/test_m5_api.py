"""M5 API checks: the engine behind /api/analyze is the split engine, and `strategy` is an optional request field."""
import os
import sys

import pytest
from fastapi.testclient import TestClient

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app import service  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app, raise_server_exceptions=False)
BODY = dict(target_sites=8, scenario="target", use_advisor=False)


def test_service_uses_the_split_engine():
    assert service.lc.__name__ == "app.engine.engine_api"


def test_default_request_keeps_the_verified_numbers_and_reports_the_strategy():
    r = client.post("/api/analyze", json=BODY)
    assert r.status_code == 200, r.text
    j = r.json()
    assert (j["status"], j["max_resource_sites"], j["max_sites"], j["recommended"]) == ("FEASIBLE", 9, 8, 8)
    assert (j["strategy"], j["strategy_used"], j["strategy_note"]) == ("capacity_first", "capacity_first", "")
    assert j["violations"] == []


def test_installed_default_is_still_4_sites():
    j = client.post("/api/analyze", json=dict(BODY, scenario="installed")).json()
    assert j["max_resource_sites"] == 4 and j["recommended"] == 4


def test_site_affinity_changes_only_the_mapping_never_feasibility():
    a = client.post("/api/analyze", json=BODY).json()
    b = client.post("/api/analyze", json=dict(BODY, strategy="site_affinity")).json()
    assert b["strategy"] == "site_affinity" and b["strategy_used"] in ("site_affinity", "capacity_first")
    for k in ("status", "max_resource_sites", "max_sites", "recommended", "explanation"):
        assert a[k] == b[k], k
    assert b["violations"] == []
    if b["strategy_used"] == "capacity_first":
        assert b["strategy_note"]
    assert a["run_id"] != b["run_id"]


def test_strategies_are_cached_separately():
    a = client.post("/api/analyze", json=dict(BODY, target_sites=3, strategy="site_affinity")).json()
    b = client.post("/api/analyze", json=dict(BODY, target_sites=3)).json()
    assert b["strategy"] == "capacity_first" and a["strategy"] == "site_affinity"


def test_unknown_strategy_is_a_422_with_a_message():
    r = client.post("/api/analyze", json=dict(BODY, strategy="magic"))
    assert r.status_code == 422 and "strategy" in r.text


def test_report_still_builds_with_the_new_engine():
    run = client.post("/api/analyze", json=dict(BODY, target_sites=2)).json()
    r = client.get(f"/api/report/{run['run_id']}")
    assert r.status_code == 200 and r.content[:2] == b"PK"
