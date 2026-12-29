from fastapi.testclient import TestClient

from server import app as A

FIELDS = {"status", "source", "block_id", "baseline_ms", "optimized_ms", "saved_ms", "escape_risk_ppm"}


def test_metrics_answer_offline_with_the_handbook_schema():
    client = TestClient(A.app)
    client.delete("/api/upload")
    for reply in (client.get("/api/tto/optimization"), client.post("/api/analyze", json={})):
        body = reply.json()
        assert reply.status_code == 200 and FIELDS <= set(body) and body["source"] == "demo"


def test_screens_open_with_demo_data_and_an_upload_replaces_it():
    with TestClient(A.app) as client:
        assert client.get("/api/source").json()["demo"] is True
        assert client.get("/api/compare").status_code == 200
        assert client.get("/api/tto/optimization").json()["source"] == "demo"
        client.post("/api/upload?add=true&name=v.csv", content="ecid,vector_id,iddq_ua\nA,1,4\n")
        assert client.get("/api/source").json()["demo"] is False
        assert len(client.get("/api/dies").json()) == 1
    A.app.state.demo = False
    A.session.active.clear()
