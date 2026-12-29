"""Plan module M8 (sample library). Run: python -m pytest tests/test_plan_m8_samples.py -q"""
import os, sys

import pytest
from fastapi.testclient import TestClient

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app import config          # noqa: E402
from app.main import app        # noqa: E402

client = TestClient(app, raise_server_exceptions=False)
SAMPLES = client.get("/api/samples").json()


def test_library_has_six_samples():
    assert [s["id"] for s in SAMPLES] == ["demo_soc_a", "small_no_ddr", "defects", "auto_mcu", "pmic", "ai_accel"]


@pytest.mark.parametrize("s", SAMPLES, ids=lambda s: s["id"])
def test_opening_a_sample_equals_uploading_it(s):
    a = client.post(f"/api/samples/{s['id']}/load").json()
    with open(os.path.join(config.SAMPLES_DIR, s["file"]), "rb") as f:
        b = client.post("/api/pinlist/validate", files={"file": (s["file"], f.read())}).json()
    assert a["summary"] == b["summary"] and a["issues"] == b["issues"] and a["rails_source"] == "live"
    assert (a["errors"] > 0) == (s["id"] == "defects")


def test_accelerator_is_infeasible_and_names_the_limit():
    j = client.post("/api/samples/ai_accel/load").json()
    r = client.post("/api/analyze", json={"pinlist_id": j["pinlist_id"], "device": "AI-ACCEL-E", "use_advisor": False}).json()
    assert r["status"] == "INFEASIBLE" and "No card in the table can carry" in r["explanation"] and "32000 Mbps" in r["explanation"]


def test_template_loads_cleanly():
    t = client.get("/api/template.csv")
    j = client.post("/api/pinlist/validate", files={"file": ("t.csv", t.content)}).json()
    assert t.status_code == 200 and j["errors"] == 0 and j["summary"]["total"] == 3


def test_unknown_sample():
    assert client.post("/api/samples/nope/load").status_code == 404
