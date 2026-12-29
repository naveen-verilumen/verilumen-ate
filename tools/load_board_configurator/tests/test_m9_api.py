"""M9 API checks. Run: python -m pytest tests/test_m9_api.py -q   (about 1-2 minutes: the engine sweep and advisor really run)"""
import io, os, sys, time
import pandas as pd, pytest
from fastapi.testclient import TestClient

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app.main import app
from app import service

client = TestClient(app, raise_server_exceptions=False)
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def wait_job(jid, timeout=180):
    t = time.time()
    while time.time() - t < timeout:
        j = client.get(f"/api/jobs/{jid}").json()
        if j["status"] in ("done", "failed"):
            return j
        time.sleep(0.5)
    raise AssertionError("job did not finish")


@pytest.fixture(scope="module")
def demo_run():
    r = client.post("/api/analyze", json={"target_sites": 8, "scenario": "target"})
    assert r.status_code == 200, r.text
    return r.json()


def demo_csv():
    return service.base()["pins"].to_csv(index=False).encode()


def test_01_health_and_security_headers():
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok", "agent": "load_board_configurator"}
    assert "frame-ancestors 'self' http://127.0.0.1:3000 http://localhost:3000" in r.headers["content-security-policy"]


def test_02_cors_allowlist_no_wildcard():
    ok = client.get("/health", headers={"Origin": "http://127.0.0.1:3000"})
    assert ok.headers.get("access-control-allow-origin") == "http://127.0.0.1:3000"
    bad = client.get("/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in bad.headers
    assert "*" not in [v for k, v in ok.headers.items() if k.startswith("access-control")]


def test_03_config_defaults():
    j = client.get("/api/config/defaults").json()
    assert len(j["cards"]) == 7 and set(j["data_categories"]) == {"A", "B", "C"} and j["installed_inventory"]["HSIO16"] == 1


def test_04_validate_demo_pinlist():
    r = client.post("/api/pinlist/validate", files={"file": ("pins.csv", demo_csv(), "text/csv")})
    j = r.json()
    assert r.status_code == 200 and j["errors"] == 0 and j["can_analyze"] and j["summary"]["total"] == 110
    assert j["source"] == "live" and j["rails_source"] == "demo"


def test_05_validate_rejects_bad_files():
    r = client.post("/api/pinlist/validate", files={"file": ("pins.pdf", b"x", "application/pdf")})
    assert r.status_code == 415 and "detail" in r.json()
    r = client.post("/api/pinlist/validate", files={"file": ("pins.csv", b"a" * (5 * 1024 * 1024 + 10), "text/csv")})
    assert r.status_code == 413
    r = client.post("/api/pinlist/validate", files={"file": ("pins.xlsx", b"not an excel file", XLSX)})
    assert r.status_code == 400 and "/" not in r.json()["detail"].replace("or", "")
    r = client.post("/api/pinlist/validate", files={"file": ("pins.csv", b"", "text/csv")})
    assert r.status_code == 400


def test_06_validate_reports_pin_defects():
    df = service.base()["pins"].copy()
    df = pd.concat([df, df.iloc[[0]]])                      # duplicate
    df.loc[df.index[1], "Pin_Type"] = "BANANA"              # unknown type
    r = client.post("/api/pinlist/validate", files={"file": ("bad.csv", df.to_csv(index=False).encode(), "text/csv")})
    j = r.json()
    assert j["errors"] >= 2 and not j["can_analyze"]
    txt = " ".join(i["issue"] for i in j["issues"])
    assert "Duplicate" in txt and "Unknown Pin_Type" in txt


def test_07_analyze_demo_target(demo_run):
    j = demo_run
    assert j["status"] == "FEASIBLE" and j["recommended"] == 8 and j["max_sites"] == 8 and j["max_resource_sites"] == 9
    assert j["violations"] == [] and j["source"] == "demo" and j["advisor_job_id"]
    assert len(j["sweep"]) == 16 and j["cards"] and j["risks"] is not None


def test_08_advisor_job_completes(demo_run):
    j = wait_job(demo_run["advisor_job_id"])
    assert j["status"] == "done", j
    b = j["result"]
    assert b["sites"] == 8 and b["layers"] and b["recs"] and b["laminates"]


def test_09_repeat_request_is_cached_and_fast(demo_run):
    t = time.time()
    r = client.post("/api/analyze", json={"target_sites": 8, "scenario": "target"}).json()
    el = time.time() - t
    assert r["cached"] and el < 2.0, el
    assert r["run_id"] != demo_run["run_id"]
    j = client.get(f"/api/jobs/{r['advisor_job_id']}").json()
    assert j["status"] == "done" and j["cached"]


@pytest.mark.parametrize("body", [
    {"target_sites": 0}, {"target_sites": 33}, {"scenario": "bogus"}, {"device": "bad;name"}, {"extra": 1},
    {"pinlist_id": "../../etc/passwd"}, {"inventory": {"DIG200": 1}},                 # inventory needs installed
    {"scenario": "installed", "inventory": {"NOPE": 1}}, {"scenario": "installed", "inventory": {"DIG200": 999}},
    {"card_overrides": {"DIG200": {"Bogus": 1}}}, {"card_overrides": {"NOPE": {"Max_IO_V": 1}}},
    {"card_overrides": {"DIG200": {"Channels_per_Card": 0}}}, {"total_slots": 0},
])
def test_10_invalid_requests_give_4xx_json(body):
    r = client.post("/api/analyze", json=body)
    assert 400 <= r.status_code < 500 and "detail" in r.json()


def test_11_unknown_pinlist_id_404():
    assert client.post("/api/analyze", json={"pinlist_id": "0" * 16}).status_code == 404


def test_12_live_upload_flow():
    pid = client.post("/api/pinlist/validate", files={"file": ("pins.csv", demo_csv(), "text/csv")}).json()["pinlist_id"]
    j = client.post("/api/analyze", json={"pinlist_id": pid, "target_sites": 4, "use_advisor": False}).json()
    assert j["source"] == "live" and j["status"] == "FEASIBLE" and j["advisor_job_id"] is None


def test_13_invalid_pin_list_is_reported_not_crashed():
    df = service.base()["pins"].copy(); df.loc[df.index[0], "Pin_Type"] = "BANANA"
    pid = client.post("/api/pinlist/validate", files={"file": ("b.csv", df.to_csv(index=False).encode(), "text/csv")}).json()["pinlist_id"]
    j = client.post("/api/analyze", json={"pinlist_id": pid}).json()
    assert j["status"] == "INVALID_INPUT" and j["advisor_job_id"] is None and j["issues"]
    assert client.get(f"/api/pinmap/{j['run_id']}").status_code == 409
    assert client.get(f"/api/report/{j['run_id']}").status_code == 200


def test_14_installed_scenario_and_overrides():
    j = client.post("/api/analyze", json={"scenario": "installed", "use_advisor": False}).json()
    assert j["status"].startswith("PARTIAL") and j["recommended"] == 4 and j["max_resource_sites"] == 4
    more = client.post("/api/analyze", json={"scenario": "installed", "use_advisor": False, "inventory":
                       {"DIG200": 2, "DIG1G6": 5, "HSIO16": 2, "DGT16": 1, "AWG8": 1, "DPS_HC": 4, "DPS_LC": 2}}).json()
    assert more["max_resource_sites"] >= j["max_resource_sites"]
    tiny = client.post("/api/analyze", json={"use_advisor": False, "total_slots": 20}).json()
    assert tiny["max_sites"] == 5                                       # Validation_Report test E


def test_15_pinmap_paging_and_filters(demo_run):
    rid = demo_run["run_id"]
    r = client.get(f"/api/pinmap/{rid}", params={"page_size": 50}).json()
    assert r["total"] == 864 and len(r["rows"]) == 50
    s = client.get(f"/api/pinmap/{rid}", params={"site": "S3", "page_size": 500}).json()
    assert s["total"] == 108 and {x["Site"] for x in s["rows"]} == {"S3"}
    p2 = client.get(f"/api/pinmap/{rid}", params={"page": 2, "page_size": 50}).json()["rows"]
    assert p2 != r["rows"]
    assert client.get(f"/api/pinmap/{rid}", params={"page_size": 501}).status_code == 422
    assert client.get(f"/api/pinmap/{rid}", params={"site": "x'; DROP"}).status_code == 422
    assert client.get("/api/pinmap/" + "0" * 16).status_code == 404
    assert client.get("/api/pinmap/not-an-id").status_code == 422


def test_16_report_download(demo_run, tmp_path):
    wait_job(demo_run["advisor_job_id"])
    r = client.get(f"/api/report/{demo_run['run_id']}")
    assert r.status_code == 200 and r.headers["content-type"] == XLSX
    f = tmp_path / "r.xlsx"; f.write_bytes(r.content)
    x = pd.read_excel(f, sheet_name=None)
    assert {"Summary", "Pin_Map", "Risks", "Advisor_Recs"} <= set(x)


def test_17_failed_job_has_clean_error(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError("[Errno 2] No such file: '/tmp/secret/dir/dataset.xlsx'")
    monkeypatch.setattr(service, "_advisor_task", boom)
    j = client.post("/api/analyze", json={"target_sites": 3}).json()          # new key: not cached
    res = wait_job(j["advisor_job_id"])
    assert res["status"] == "failed" and "/tmp" not in res["error"] and "<path>" in res["error"]


def test_18_demo_route_and_tto_placeholder():
    j = client.get("/api/demo").json()
    assert j["source"] == "demo" and j["status"] == "FEASIBLE"
    t = client.get("/api/tto/optimization").json()
    assert t["block_id"] == "load_board_configurator" and t["escape_risk_ppm"] == 0 and t["status"] == "not_implemented"


def test_19_no_stray_temp_dirs():
    import glob, tempfile
    time.sleep(1)
    assert not [p for p in glob.glob(os.path.join(tempfile.gettempdir(), "lbc_*")) if os.path.isdir(p)]


def test_20_all_planned_routes_in_openapi():
    paths = set(client.get("/openapi.json").json()["paths"])
    for p in ["/health", "/api/tto/optimization", "/api/config/defaults", "/api/pinlist/validate", "/api/analyze",
              "/api/jobs/{job_id}", "/api/pinmap/{run_id}", "/api/report/{run_id}", "/api/demo"]:
        assert p in paths, p
