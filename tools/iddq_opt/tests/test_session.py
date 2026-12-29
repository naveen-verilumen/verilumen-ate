from pathlib import Path

from fastapi.testclient import TestClient

from server import app as A

c = TestClient(A.app)


def send(name, text):
    return c.post(f"/api/upload?name={name}", content=text)


def test_upload_drives_pages_and_reset():
    assert send("v.csv", "ecid,vector_id,iddq_ua\nX1,1,4\nX1,2,7\n").status_code == 200
    assert c.get("/api/dies?failed=true").json()[0]["ECID"] == "X1"
    assert len(c.get("/api/dies/X1/vectors").json()) == 2
    assert sum(b["dies"] for b in c.get("/api/delta-histogram").json()) == 1
    assert send("s.csv", "ecid,t_ms,measured_ua,range_change\nY1,1,5,True\nY1,0.5,6,True\n").status_code == 200
    assert c.get("/api/settle").json() == ["Y1"]
    assert c.get("/api/settle/Y1").json()[0]["t_ms"] == 0.5
    assert c.delete("/api/upload").json()["file"] is None
    assert send("bad.csv", "a,b\n1,2\n").status_code == 400
