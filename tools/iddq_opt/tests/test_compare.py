from fastapi.testclient import TestClient

from server import app as A

c = TestClient(A.app)


def test_overview_values_come_from_uploaded_data():
    c.delete("/api/upload")
    rows = "ecid,vector_id,iddq_ua\n" + "".join(f"A,{v},4\nB,{v},{20 if v == '3' else 4}\n" for v in ["1", "2", "3", "R1", "R2"])
    c.post("/api/upload?name=v.csv", content=rows)
    c.post("/api/upload?add=true&name=s.csv", content="ecid,t_ms,measured_ua,range_change\n" + "".join(f"A,{i / 2},4,True\n" for i in range(1, 81)))
    r = {x["name"]: x for x in c.get("/api/compare?phase=3").json()["rows"]}
    assert r["Old fails still caught"]["value"].startswith("0.0%")
    assert r["Old fails still caught"]["source"] == "your file"
    c.delete("/api/upload")
    assert c.get("/api/compare?phase=9").status_code == 422
