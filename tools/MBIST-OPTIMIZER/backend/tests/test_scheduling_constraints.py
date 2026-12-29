import json
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.api.scheduling_constraints import get_constraint_store
from app.core.config import settings
from app.core.errors import ConstraintConfigError
from app.main import app
from app.techniques.scheduling.constraints import (
    EXPERIMENTAL_POWER_CAP_MW,
    ConstraintStore,
    default_constraints,
    validate_constraints,
)

CSV_NAMES = ("memories.csv", "die_results.csv", "fail_events.csv")


@pytest.fixture
def store(tmp_path: Path) -> ConstraintStore:
    path = tmp_path / "scheduling_constraints.json"
    path.write_text(settings.constraints_path.read_text(encoding="utf-8"), encoding="utf-8")
    instance = ConstraintStore(path)
    app.dependency_overrides[get_constraint_store] = lambda: instance
    yield instance
    app.dependency_overrides.pop(get_constraint_store, None)


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def _memories() -> pd.DataFrame:
    return pd.read_csv(settings.data_dir / "memories.csv")


def test_shipped_configuration_starts_unset():
    stored = ConstraintStore(settings.constraints_path).load()
    assert stored.global_power_cap_mw is None
    assert stored.global_power_cap_status == "unset"
    assert stored.controller_constraint_enabled is False
    assert stored.zone_limits_mw == {}
    assert stored.objective_id == "minimize_inventory_scheduling_makespan"


def test_sheet_keeps_time_metrics_separate(client: TestClient, store: ConstraintStore):
    body = client.get("/api/scheduling/constraints").json()
    baselines = {item["id"]: item for item in body["baselines"]}
    assert baselines["inventory-serial-march"]["value"] == 78.604
    assert baselines["die-mean-march"]["value"] == 309.991
    assert baselines["die-mean-total"]["value"] == 634.174
    assert baselines["inventory-makespan"]["value"] is None
    assert baselines["inventory-makespan"]["kind"] == "not_calculated"
    assert body["optimizer_implemented"] is True
    assert body["validation"]["optimizer_ran"] is False
    assert body["validation"]["power_constrained_feasibility_claimed"] is False
    assert body["validation"]["status"] == "power_feasibility_not_claimed"
    assert body["global_power_cap"]["silicon_limit"] is False
    assert all(zone["limit_status"] == "unset" for zone in body["zones"])
    assert all(zone["validation"] == "unvalidated" for zone in body["zones"])
    assert sum(zone["memory_count"] for zone in body["zones"]) == 1200


def test_experimental_power_cap_is_labeled_and_reloads(client: TestClient, store: ConstraintStore):
    response = client.put(
        "/api/scheduling/constraints/power-cap",
        json={"use_experimental_scenario": True},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["global_power_cap"]["value_mw"] == EXPERIMENTAL_POWER_CAP_MW
    assert body["global_power_cap"]["status"] == "experimental_assumption"
    assert body["global_power_cap"]["silicon_limit"] is False
    assert body["experimental_power_scenario"]["applied"] is True
    assert body["validation"]["power_constrained_feasibility_claimed"] is False
    assert body["validation"]["single_memory_power_screen"] == "passed"
    reloaded = ConstraintStore(store.path).load()
    assert reloaded.global_power_cap_mw == EXPERIMENTAL_POWER_CAP_MW
    assert reloaded.global_power_cap_status == "experimental_assumption"


def test_invalid_power_caps_are_rejected_without_saving(client: TestClient, store: ConstraintStore):
    for payload in ({"value_mw": 0}, {"value_mw": -5}):
        response = client.put("/api/scheduling/constraints/power-cap", json=payload)
        assert response.status_code == 422
        assert ConstraintStore(store.path).load().global_power_cap_mw is None
    both = client.put(
        "/api/scheduling/constraints/power-cap",
        json={"value_mw": 10, "use_experimental_scenario": True},
    )
    assert both.status_code == 422


def test_unset_power_cap_does_not_claim_feasibility(client: TestClient, store: ConstraintStore):
    client.put("/api/scheduling/constraints/power-cap", json={"use_experimental_scenario": True})
    cleared = client.put("/api/scheduling/constraints/power-cap", json={"value_mw": None})
    assert cleared.status_code == 200
    body = cleared.json()
    assert body["global_power_cap"]["value_mw"] is None
    assert body["global_power_cap"]["status"] == "unset"
    assert body["validation"]["status"] == "power_feasibility_not_claimed"
    assert body["validation"]["power_constrained_feasibility_claimed"] is False
    assert body["validation"]["single_memory_power_screen"] == "not_applicable"


def test_user_power_cap_below_a_memory_is_infeasible_and_kept(client: TestClient, store: ConstraintStore):
    response = client.put("/api/scheduling/constraints/power-cap", json={"value_mw": 0.01})
    assert response.status_code == 200
    body = response.json()
    assert body["global_power_cap"]["status"] == "user_entered"
    assert body["validation"]["status"] == "invalid"
    assert body["validation"]["single_memory_power_screen"] == "failed"
    assert any(item["code"] == "memory_exceeds_global_cap" for item in body["validation"]["issues"])
    assert ConstraintStore(store.path).load().global_power_cap_mw == 0.01


def test_controller_constraint_can_be_enabled_and_disabled(client: TestClient, store: ConstraintStore):
    enabled = client.put("/api/scheduling/constraints/controller", json={"enabled": True}).json()
    assert enabled["controller_constraint"]["enabled"] is True
    assert enabled["controller_constraint"]["hardware_confirmed"] is False
    assert enabled["controller_constraint"]["status"] == "experimental_assumption"
    assert ConstraintStore(store.path).load().controller_constraint_enabled is True
    disabled = client.put("/api/scheduling/constraints/controller", json={"enabled": False}).json()
    assert disabled["controller_constraint"]["enabled"] is False
    assert any(item["code"] == "controller_rule_disabled" for item in disabled["validation"]["issues"])


def test_missing_zone_limits_stay_unvalidated_and_unknown_zones_are_rejected(client: TestClient, store: ConstraintStore):
    sheet = client.get("/api/scheduling/constraints").json()
    assert any(item["code"] == "zone_limits_unset" for item in sheet["validation"]["issues"])
    zone_id = sheet["zones"][0]["zone_id"]
    unknown = client.put("/api/scheduling/constraints/zones/NOT_A_ZONE", json={"limit_mw": 10})
    assert unknown.status_code == 422
    assert "NOT_A_ZONE" not in ConstraintStore(store.path).load().zone_limits_mw
    invalid = client.put(f"/api/scheduling/constraints/zones/{zone_id}", json={"limit_mw": -2})
    assert invalid.status_code == 422
    saved = client.put(f"/api/scheduling/constraints/zones/{zone_id}", json={"limit_mw": 0.01}).json()
    zone = next(item for item in saved["zones"] if item["zone_id"] == zone_id)
    assert zone["validation"] == "infeasible"
    assert zone["limit_mw"] == 0.01
    others = [item for item in saved["zones"] if item["zone_id"] != zone_id]
    assert all(item["validation"] == "unvalidated" for item in others)
    cleared = client.delete(f"/api/scheduling/constraints/zones/{zone_id}").json()
    assert next(item for item in cleared["zones"] if item["zone_id"] == zone_id)["limit_mw"] is None


def test_duplicate_and_missing_memory_ids(client: TestClient, store: ConstraintStore):
    ids = _memories()["mem_id"].tolist()
    duplicated = client.post(
        "/api/scheduling/constraints/validate",
        json={"memory_ids": [ids[0], ids[0]]},
    ).json()
    codes = {item["code"] for item in duplicated["issues"]}
    assert "duplicate_schedule_ids" in codes
    assert "missing_memory_ids" in codes
    assert duplicated["status"] == "invalid"
    unknown = client.post(
        "/api/scheduling/constraints/validate",
        json={"memory_ids": ids + ["MEM_DOES_NOT_EXIST"]},
    ).json()
    assert any(item["code"] == "unknown_memory_ids" for item in unknown["issues"])
    assert any(item["code"] == "duplicate_schedule_ids" for item in unknown["issues"]) is False


def test_invalid_inventory_power_is_reported_without_touching_the_csv(tmp_path: Path):
    before = {name: (settings.data_dir / name).read_bytes() for name in CSV_NAMES}
    memories = _memories()
    memories.loc[0, "test_power_mw"] = -3
    result = validate_constraints(default_constraints(), memories)
    assert result.status == "invalid"
    assert any(item.code == "invalid_power_values" for item in result.issues)
    memories = _memories()
    memories.loc[0, "march_ss_time_us"] = 0
    timed = validate_constraints(default_constraints(), memories)
    assert any(item.code == "invalid_march_time" for item in timed.issues)
    duplicated = pd.concat([memories, memories.iloc[[0]]], ignore_index=True)
    repeated = validate_constraints(default_constraints(), duplicated)
    assert any(item.code == "duplicate_memory_ids" for item in repeated.issues)
    after = {name: (settings.data_dir / name).read_bytes() for name in CSV_NAMES}
    assert before == after
    assert not (tmp_path / "unused").exists()


def test_malformed_configuration_is_not_replaced(tmp_path: Path):
    path = tmp_path / "scheduling_constraints.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(ConstraintConfigError):
        ConstraintStore(path).load()
    assert path.read_text(encoding="utf-8") == "{"


def test_reload_after_save_round_trip(tmp_path: Path):
    path = tmp_path / "scheduling_constraints.json"
    store = ConstraintStore(path)
    stored = default_constraints()
    stored.controller_constraint_enabled = True
    stored.global_power_cap_mw = 171.179
    stored.global_power_cap_status = "experimental_assumption"
    stored.global_power_cap_origin = "round trip"
    stored.zone_limits_mw = {"Z00": 12.5}
    store.save(stored)
    loaded = ConstraintStore(path).load()
    assert loaded.model_dump() == stored.model_dump()
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["zone_limits_mw"]["Z00"] == 12.5


def test_non_finite_power_cap_is_rejected():
    from app.techniques.scheduling.constraints import _finite_mw

    with pytest.raises(ConstraintConfigError):
        _finite_mw(float("inf"), "Global power cap")
    with pytest.raises(ConstraintConfigError):
        _finite_mw(float("nan"), "Global power cap")


def test_approved_status_in_the_file_is_rejected(tmp_path: Path):
    path = tmp_path / "scheduling_constraints.json"
    path.write_text(
        json.dumps(
            {
                "objective_id": "minimize_inventory_scheduling_makespan",
                "global_power_cap_mw": 171.179,
                "global_power_cap_status": "approved_silicon_limit",
                "global_power_cap_origin": "no",
                "controller_constraint_enabled": False,
                "zone_limits_mw": {},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ConstraintConfigError):
        ConstraintStore(path).load()
