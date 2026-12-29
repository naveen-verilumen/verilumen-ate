from fastapi.testclient import TestClient

from server import app as A

client = TestClient(A.app)


def test_bounds_and_no_data():
    client.delete("/api/upload")
    assert client.post("/api/analyze", json={"phase": 9}).status_code == 422
    for url in ("/api/dies", "/api/settle", "/api/validation", "/api/delta-histogram", "/api/compare"):
        assert client.get(url).status_code == 404
    assert {i["status"] for i in client.get("/api/tests").json()["items"]} == {"No data"}


def test_full_workbook(raw):
    assert client.post("/api/upload?name=IDDQ_Dataset.xlsx", content=raw).json()["counts"]["Fail"] == 104
    assert client.get("/api/compare?phase=3").json()["calculated_ms"] == 51.3
    client.delete("/api/upload")


def test_health_and_headers():
    r = client.get("/health")
    assert r.json() == {"status": "ok", "agent": "iddq_opt"}
    assert "frame-ancestors" in r.headers["content-security-policy"]
