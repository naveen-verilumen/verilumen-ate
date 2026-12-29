import io

import pandas as pd
from fastapi.testclient import TestClient

from iddq_opt import hardware
from server import app as A

c = TestClient(A.app)


def book(sheets):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as x:
        for n, f in sheets.items():
            f.to_excel(x, sheet_name=n, index=False)
    return buf.getvalue()


def test_every_item_listed_and_hardware_sheets_used():
    c.delete("/api/upload")
    ids = [i["id"] for i in c.get("/api/tests").json()["items"]]
    assert ids == [f"I{n}" for n in range(1, 8)] + ["T1", "T2", "T3", "T4", "T6", "T7", "A/B"]
    data = book({"timing": pd.DataFrame([{"phase": 3, "entry_ms": 3.0, "base_ms": 27.0, "coverage_ms": 17.0}])})
    assert c.post("/api/upload?name=hw.xlsx", content=data).status_code == 200
    r = {i["id"]: i for i in c.get("/api/tests").json()["items"]}
    assert r["T6"]["status"] == "Pass" and r["T1"]["status"] == "No data"
    c.post("/api/upload?add=true&name=v.csv", content="ecid,vector_id,iddq_ua\nA,1,4\nA,2,4\n")
    c.post("/api/upload?add=true&name=s.csv", content="ecid,t_ms,measured_ua,range_change\n" + "".join(f"A,{i / 2},4,True\n" for i in range(1, 81)))
    assert c.get("/api/compare?phase=3").json()["calculated_ms"] == 47.0
    assert set(pd.ExcelFile(io.BytesIO(c.get("/api/template").content)).sheet_names) == set(hardware.SHEETS)

def test_hardware_files_add_up():
    c.delete("/api/upload")
    add = "/api/upload?add=true&name="
    assert c.post(add + "v.csv", content="ecid,vector_id,iddq_ua\nA,1,4\nA,2,4\n").status_code == 200
    assert c.post(add + "hw.xlsx", content=book({"timing": pd.DataFrame([{"phase": 3, "entry_ms": 3, "base_ms": 27, "coverage_ms": 17}])})).status_code == 200
    r = {i["id"]: i for i in c.get("/api/tests").json()["items"]}
    assert r["I2"]["status"] == "Pass" and r["T6"]["status"] == "Pass"
    assert c.get("/api/source").json()["file"] == "v.csv + hw.xlsx"
    assert c.post(add + "x.csv", content="a,b\n1,2\n").status_code == 400
    # template with only one sheet filled is added on top, without losing the timing
    mode = book({n: pd.DataFrame(columns=cols) if n != "mode_register" else pd.DataFrame({"ecid": ["A"], "power_down_ok": [True]})
                 for n, cols in hardware.SHEETS.items()})
    assert c.post("/api/upload?add=true&name=mode.xlsx", content=mode).status_code == 200
    r = {i["id"]: i for i in c.get("/api/tests").json()["items"]}
    assert r["I1"]["status"] == "Pass" and r["I1"]["source"] == "mode.xlsx" and r["T6"]["source"] == "hw.xlsx"
    c.delete("/api/upload")
