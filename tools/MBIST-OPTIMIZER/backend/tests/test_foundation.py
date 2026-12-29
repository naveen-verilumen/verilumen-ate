from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.api.health import get_repository
from app.core.config import settings
from app.core.errors import DatasetLoadError
from app.data.checks import duplicate_die_memory
from app.data.loader import load_bundle
from app.main import app
from app.techniques.scheduling import build_schedule

EXPECTED_ROWS = {
    "memories.csv": 1200,
    "die_results.csv": 76080,
    "fail_events.csv": 10467,
}
EXPECTED_COLUMNS = {
    "memories.csv": 19,
    "die_results.csv": 26,
    "fail_events.csv": 13,
}


@pytest.fixture(scope="session")
def frames() -> dict[str, pd.DataFrame]:
    loaded = {}
    for name in EXPECTED_ROWS:
        loaded[name] = pd.read_csv(settings.data_dir / name)
    return loaded


@pytest.fixture(scope="session")
def client() -> TestClient:
    return TestClient(app)


def test_source_files_exist():
    for name in EXPECTED_ROWS:
        assert (settings.data_dir / name).is_file()


def test_schema_and_discovery_counts(frames):
    for name, rows in EXPECTED_ROWS.items():
        frame = frames[name]
        assert len(frame) == rows
        assert frame.shape[1] == EXPECTED_COLUMNS[name]
        assert int(frame.isna().sum().sum()) == 0
        assert int(frame.duplicated().sum()) == 0


def test_identifier_uniqueness(frames):
    assert frames["memories.csv"]["mem_id"].is_unique
    assert frames["die_results.csv"]["die_id"].is_unique
    dies = frames["die_results.csv"]
    assert not dies.duplicated(["wafer_id", "die_x", "die_y"]).any()


def test_foreign_keys(frames):
    events = frames["fail_events.csv"]
    assert events["die_id"].isin(frames["die_results.csv"]["die_id"]).all()
    assert events["mem_id"].isin(frames["memories.csv"]["mem_id"]).all()


def test_duplicate_event_pairs_are_detected_and_kept(frames):
    events = frames["fail_events.csv"]
    keys, rows, labels = duplicate_die_memory(events)
    assert keys == 4
    assert rows == 8
    assert any("D010364" in label and "MEM0966" in label for label in labels)
    assert len(events) == 10467


def test_missing_file(tmp_path: Path):
    with pytest.raises(DatasetLoadError, match="memories.csv"):
        load_bundle(tmp_path)


def test_malformed_file(tmp_path: Path):
    (tmp_path / "memories.csv").write_text("a,b\n1,2,3\n", encoding="utf-8")
    (tmp_path / "die_results.csv").write_text("die_id\nD0\n", encoding="utf-8")
    (tmp_path / "fail_events.csv").write_text("die_id,mem_id\nD0,M0\n", encoding="utf-8")
    with pytest.raises(DatasetLoadError, match="memories.csv"):
        load_bundle(tmp_path)


def test_empty_file(tmp_path: Path):
    (tmp_path / "memories.csv").write_text("", encoding="utf-8")
    with pytest.raises(DatasetLoadError, match="empty"):
        load_bundle(tmp_path)


def test_health(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["dataset_loaded"] is True
    assert body["files"] == ["memories.csv", "die_results.csv", "fail_events.csv"]
    assert "\\" not in (body["detail"] or "")


def test_missing_file_api_is_explicit():
    class Broken:
        def get(self):
            raise DatasetLoadError("Required dataset file is missing: memories.csv")

    app.dependency_overrides[get_repository] = lambda: Broken()
    try:
        local = TestClient(app)
        health = local.get("/api/health")
        summary = local.get("/api/dataset/summary")
    finally:
        app.dependency_overrides.clear()
    assert health.status_code == 200
    assert health.json()["status"] == "degraded"
    assert "memories.csv" in health.json()["detail"]
    assert summary.status_code == 503
    assert "memories.csv" in summary.json()["detail"]


def test_dataset_summary_matches_files(client: TestClient, frames):
    body = client.get("/api/dataset/summary").json()
    assert "synthetic" in body["synthetic_notice"].lower()
    by_name = {item["file_name"]: item for item in body["files"]}
    for name, frame in frames.items():
        assert by_name[name]["row_count"] == len(frame)
        assert by_name[name]["column_count"] == frame.shape[1]


def test_validation_matches_files(client: TestClient, frames):
    body = client.get("/api/dataset/validation").json()
    assert body["failures"] == 0
    assert body["status"] == "warn"
    checks = {item["id"]: item for item in body["checks"]}
    assert checks["memories.csv-rows"]["actual"] == str(len(frames["memories.csv"]))
    assert checks["die_results.csv-rows"]["actual"] == str(len(frames["die_results.csv"]))
    assert checks["fail_events.csv-rows"]["actual"] == str(len(frames["fail_events.csv"]))
    assert checks["mem-id-unique"]["status"] == "pass"
    assert checks["die-id-unique"]["status"] == "pass"
    assert checks["fk-die"]["status"] == "pass"
    assert checks["fk-mem"]["status"] == "pass"
    assert checks["event-die-memory"]["status"] == "warn"
    assert checks["march-ss-flag"]["status"] == "warn"
    assert checks["two-time-models"]["status"] == "warn"


def test_table_endpoints(client: TestClient, frames):
    memories = client.get("/api/dataset/memories/summary").json()
    dies = client.get("/api/dataset/dies/summary").json()
    events = client.get("/api/dataset/fault-events/summary").json()
    assert memories["row_count"] == len(frames["memories.csv"])
    assert dies["row_count"] == len(frames["die_results.csv"])
    assert events["row_count"] == len(frames["fail_events.csv"])
    assert {column["name"] for column in memories["columns"]} == set(frames["memories.csv"].columns)
    assert memories["sample_rows"][0]["mem_id"] == frames["memories.csv"].iloc[0]["mem_id"]


def test_dashboard_uses_file_statistics(client: TestClient, frames):
    body = client.get("/api/dashboard/overview?dataset=raw").json()
    memories = frames["memories.csv"]
    dies = frames["die_results.csv"]
    assert body["optimization_executed"] is False
    assert body["memory_count"] == len(memories)
    assert body["die_count"] == len(dies)
    assert body["fault_event_count"] == len(frames["fail_events.csv"])
    quantities = {item["id"]: item["value"] for item in body["time_quantities"]}
    assert quantities["inventory-serial-march"] == round(float(memories["march_ss_time_us"].sum()) / 1000, 3)
    assert quantities["die-mean-total"] == round(float(dies["t_total_baseline_ms"].mean()), 3)
    assert quantities["inventory-serial-march"] != quantities["die-mean-march"]
    fault_chart = next(item for item in body["distributions"] if item["id"] == "fault-type")
    assert sum(point["value"] for point in fault_chart["points"]) == len(frames["fail_events.csv"])
    march = next(item for item in body["distributions"] if item["id"] == "march-ss-time")
    march_ms = memories["march_ss_time_us"].astype(float) / 1000.0
    assert sum(point["value"] for point in march["points"]) == len(memories)
    assert march["average"] == round(float(march_ms.mean()), 3)
    assert march["median"] == round(float(march_ms.median()), 3)
    assert march["maximum"] == round(float(march_ms.max()), 3)


def test_techniques_do_not_claim_results(client: TestClient):
    scheduling = client.get("/api/techniques/scheduling").json()
    assert scheduling["schedule_produced"] is False
    assert scheduling["power_cap_mw"] is None
    assert scheduling["claimed_time_reduction_percent"] is None


def test_scheduling_entry_point_does_not_invent_a_power_limit():
    metrics = build_schedule()
    assert metrics.power_constrained_feasibility_claimed is False
    assert metrics.power_validation == "not_validated"
    assert metrics.production_ready is False
    assert metrics.silicon_power_limit is False
    assert "power_not_validated" in metrics.labels
