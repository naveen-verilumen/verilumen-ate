"""Plan module M7 (universal ingestion). Run: python -m pytest tests/test_plan_m7_ingest.py -q"""
import io, json, os, sys

import pandas as pd
import pytest
from fastapi.testclient import TestClient

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app import service                      # noqa: E402
from app.ingest import ingest, IngestError   # noqa: E402
from app.main import app                     # noqa: E402

client = TestClient(app, raise_server_exceptions=False)
BASE = "Pin_Name,Pin_Type,Group_Port,Data_Rate_Mbps,Voltage_V\nGPIO0,DIG_IO,GPIO,100,1.8\nGPIO1,DIG_IO,GPIO,100,1.8\n"


def upload(text, name="a.csv", **params):
    data = text if isinstance(text, bytes) else text.encode()
    r = client.post("/api/pinlist/validate", files={"file": (name, data)}, params=params)
    return r


def analyze(j, **kw):
    r = client.post("/api/analyze", json=dict(pinlist_id=j["pinlist_id"], device="X", use_advisor=False, **kw))
    assert r.status_code == 200, r.text
    return r.json()


def test_canonical_file_is_unchanged():
    got = ingest("a.csv", BASE.encode())
    old = pd.read_csv(io.StringIO(BASE))
    assert got["pins"]["Pin_Name"].tolist() == old["Pin_Name"].tolist()
    assert got["pins"]["Data_Rate_Mbps"].tolist() == [100, 100] and not got["report"]["inferred"] and not got["report"]["needs_mapping"]


def test_demo_workbook_gives_same_result_as_strict_mode():
    with open(os.path.join(ROOT, "app", "data", "Tester_Dataset.xlsx"), "rb") as f:
        data = f.read()
    a, b = upload(data, "d.xlsx").json(), upload(data, "d.xlsx", strict=True).json()
    assert a["summary"] == b["summary"] and a["issues"] == b["issues"] and a["rails_source"] == "live"
    for sc in ("target", "installed"):
        x, y = analyze(a, scenario=sc), analyze(b, scenario=sc)
        assert (x["status"], x["max_sites"], x["util"], x["power"]) == (y["status"], y["max_sites"], y["util"], y["power"])


@pytest.mark.parametrize("name,text", [
    ("renamed.csv", "Signal Name,Direction,Speed,VIO,Interface\nGPIO0,inout,100,1.8,GPIO\nGPIO1,bidir,100,1.8,GPIO\n"),
    ("semi.csv", "Pin;Type;Data Rate;Voltage\nGPIO0;io;100;1,8\nGPIO1;io;100;1,8\n"),
    ("tab.tsv", "pin\ttype\trate (Mbps)\tvoltage\nGPIO0\tdig_io\t100\t1V8\nGPIO1\tdig_io\t100\t1800mV\n"),
    ("units.txt", "Pin_Name|Pin_Type|Data_Rate_Mbps|Voltage_V\nGPIO0|DIG_IO|0.1 Gbps|1.8V\nGPIO1|DIG_IO|100 MHz|1.8 V\n"),
    ("list.json", json.dumps([{"pin": f"GPIO{i}", "type": "io", "rate": 100, "voltage": 1.8} for i in range(2)])),
])
def test_layouts_and_units(name, text):
    j = upload(text, name).json()
    assert j["errors"] == 0 and j["can_analyze"], j
    assert [(r["Pin_Type"], r["Data_Rate_Mbps"], r["Voltage_V"]) for r in j["preview"]] == [("DIG_IO", 100, 1.8)] * 2


def test_excel_with_banner_and_blank_rows():
    rows = [["ACME confidential"], [], ["Signal", "Type", "Rate", "Voltage"], ["GPIO0", "io", 100, 1.8], [], ["GPIO1", "io", 100, 1.8]]
    b = io.BytesIO()
    with pd.ExcelWriter(b, engine="openpyxl") as w:
        pd.DataFrame(rows).to_excel(w, index=False, header=False, sheet_name="Signals")
    j = upload(b.getvalue(), "banner.xlsx").json()
    assert j["errors"] == 0 and j["report"]["header_row"] == 3 and j["summary"]["total"] == 2


def test_missing_columns_are_inferred_and_flagged():
    j = upload("Pin_Name\nSPI_CLK\nSPI_D0\nVDD_CORE\nVDD_CORE_1\nGND\n").json()
    assert j["errors"] == 0 and j["summary"]["total"] == 2 and j["report"]["rows_dropped"] == 3
    assert {x["Data_Rate_Mbps"] for x in j["preview"]} == {50}
    assert j["report"]["suggested_rails"][0]["Ball_Count"] == 2
    text = " ".join(j["report"]["inferred"])
    assert "Pin_Type guessed" in text and "default table" in text and "NOT checked" in text


def test_an_empty_rate_cell_stays_an_error():
    j = upload(BASE + "GPIO2,DIG_IO,GPIO,,1.8\n").json()
    assert j["errors"] == 1 and "Missing Data_Rate_Mbps" in j["issues"][0]["issue"]


def test_unrecognised_columns_ask_for_mapping_then_work():
    j = upload("Foo,Bar\nGPIO0,DIG_IO\n").json()
    assert j["report"]["needs_mapping"] and not j["can_analyze"]
    assert client.post("/api/analyze", json={"pinlist_id": j["pinlist_id"]}).status_code == 409
    r = client.post(f"/api/pinlist/{j['pinlist_id']}/mapping", json={"mapping": {"Pin_Name": "Foo", "Pin_Type": "Bar"}})
    assert r.status_code == 200 and not r.json()["report"]["needs_mapping"] and r.json()["summary"]["total"] == 1


def test_fuzzy_column_needs_confirmation():
    j = upload("Pin_Nmae,Pin_Type,Data_Rate_Mbps\nGPIO0,DIG_IO,100\n").json()
    assert j["report"]["needs_mapping"] and not j["can_analyze"]


def test_other_device_never_gets_demo_rails_silently():
    j = upload(BASE).json()
    assert j["rails_source"] == "missing"
    a = analyze(j)
    assert a["rails_source"] == "missing" and not a["power"] and a["explanation"].startswith("POWER NOT CHECKED")
    assert any(r["Risk"] == "Power rails not provided" for r in a["risks"])
    rep = pd.read_excel(io.BytesIO(client.get(f"/api/report/{a['run_id']}").content), sheet_name=None)
    assert "Input_Mapping" in rep and "Power_Allocation" not in rep and "Power_Summary" not in rep


def test_user_rails_and_demo_rails_by_choice():
    pid = upload(BASE).json()["pinlist_id"]
    rail = {"Rail_Name": "VDD", "Voltage_V": "1.8", "Max_Current_A": "0.5", "Ball_Count": "4"}
    j = client.post(f"/api/pinlist/{pid}/rails", json={"rails": [rail]}).json()
    assert j["rails_source"] == "user" and analyze(j)["power"][0]["Rail"] == "VDD"
    assert client.post(f"/api/pinlist/{pid}/rails", json={"rails": [dict(rail, Max_Current_A="x")]}).status_code == 422
    assert client.post(f"/api/pinlist/{pid}/rails", json={"use_demo": True}).json()["rails_source"] == "demo-confirmed"


def test_formula_text_is_not_a_formula_in_the_report():
    from openpyxl import load_workbook
    a = analyze(upload(BASE + '"=1+1",DIG_IO,GPIO,100,1.8\n').json())
    wb = load_workbook(io.BytesIO(client.get(f"/api/report/{a['run_id']}").content))
    assert not [c.value for ws in wb for row in ws.iter_rows() for c in row if c.data_type == "f"]


def test_bad_files():
    assert upload(b"\x00\x01\x02" * 10, "x.csv").status_code == 400
    assert upload(b"not a zip", "x.xlsx").status_code == 400
    assert upload(b"a", "x.exe").status_code == 415
    with pytest.raises(IngestError):
        ingest("x.json", b"{}")
