import hashlib
import json

from fastapi.testclient import TestClient
import pytest

from app.core.config import settings
from app.main import app
from app.services.memory_profile_service import MemoryProfileService


ARCH = "PMIC-7A-SYNTH-V1.2"
DATASET = "1.0.0-generated-v1.2"
BASE = f"/api/memory-profiles/{ARCH}/{DATASET}"
SCHEMA = "memory_profile.schema.json"
PROFILE = "pmic_7a_synth_v1_2.memory_profile.json"
AUDIT = "pmic_7a_synth_v1_2.validation.json"

client = TestClient(app)


@pytest.fixture
def copied_reports(tmp_path, monkeypatch):
    source = settings.reports_dir / "memory_profiling"
    target = tmp_path / "memory_profiling"
    target.mkdir()
    for name in (SCHEMA, PROFILE, AUDIT):
        (target / name).write_bytes((source / name).read_bytes())
    monkeypatch.setattr(settings, "reports_dir", tmp_path)
    return target


def _write_profile(target, document):
    payload = json.dumps(document).encode()
    (target / PROFILE).write_bytes(payload)
    audit = json.loads((target / AUDIT).read_bytes())
    audit["profile_sha256"] = hashlib.sha256(payload).hexdigest()
    (target / AUDIT).write_text(json.dumps(audit), encoding="utf-8")


def test_summary_and_version_isolation(copied_reports):
    response = client.get(BASE)
    assert response.status_code == 200
    data = response.json()
    assert (data["architecture_version"], data["dataset_version"], data["schema_version"]) == (
        ARCH, DATASET, "1.0.0",
    )
    assert data["counts"]["memories"] == 24
    assert data["field_availability"] == {"KNOWN": 1002, "UNKNOWN": 552}
    assert data["field_provenance"] == {"SYNTHETIC": 909, "ENGINEERING_SPECIFIED": 93, "UNKNOWN": 552}
    assert data["known_fraction"] == pytest.approx(1002 / 1554)
    assert data["profile_sha256"] == hashlib.sha256((copied_reports / PROFILE).read_bytes()).hexdigest()
    assert client.get(f"/api/memory-profiles/arch-syn-5.0.0/{DATASET}/memories").status_code == 404
    assert client.get(f"/api/memory-profiles/{ARCH}/1.0.0/memories/MEM_SRAM_B0").status_code == 404


def test_combined_filters_controller_and_missing_ids(copied_reports):
    response = client.get(f"{BASE}/memories", params={"controller_id": "CTRL_ANA_0", "memory_type": "SRAM_DP"})
    assert response.status_code == 200
    ids = [row["memory_id"]["value"] for row in response.json()]
    assert ids == [f"MEM_ADC_FIFO{i}" for i in range(4)] + [f"MEM_COMM_BUF{i}" for i in range(4)]
    assert len(client.get(f"{BASE}/memories", params={"memory_type": "SRAM_SP"}).json()) == 12
    response = client.get(f"{BASE}/memories", params={"controller_id": "CTRL_ANA_0", "memory_type": "SRAM_SP"})
    assert response.status_code == 200 and response.json() == []
    assert client.get(f"{BASE}/memories", params={"controller_id": "NO_CTRL"}).json() == []
    controller = client.get(f"{BASE}/controllers/CTRL_ANA_0")
    assert controller.status_code == 200
    assert controller.json()["memory_ids"] == ids
    assert controller.json()["controller"]["bira_supported"]["value"] is False
    assert client.get(f"{BASE}/memories/NO_MEM").status_code == 404
    assert client.get(f"{BASE}/controllers/NO_CTRL").status_code == 404


def test_detail_preserves_envelopes_and_nulls_and_cannot_mutate_indexes(copied_reports):
    detail = client.get(f"{BASE}/memories/MEM_SRAM_B0")
    assert detail.status_code == 200
    data = detail.json()
    doc = json.loads((copied_reports / PROFILE).read_bytes())
    assert data["memory"] == doc["memories"]["MEM_SRAM_B0"]
    assert data["controller"] == doc["controllers"]["CTRL_SRAM_0"]
    assert data["timing"] == [row for row in doc["timing"] if row["memory_id"]["value"] == "MEM_SRAM_B0"]
    assert data["power_profiles"] == [row for row in doc["power_profiles"] if row["memory_id"]["value"] == "MEM_SRAM_B0"]
    unknown = data["memory"]["sub_bank_count"]
    assert unknown["value"] is None and unknown["availability"] == "UNKNOWN" and unknown["reason"]
    assert unknown["unit"] == "bank" and unknown["sources"]

    service = MemoryProfileService.load(copied_reports.parent, ARCH, DATASET)
    with pytest.raises(TypeError):
        service._by_controller["CTRL_SRAM_0"] = ("NO_MEM",)
    with pytest.raises(TypeError):
        service._memories["MEM_SRAM_B0"]["memory_type"]["value"] = "NO_TYPE"
    service.get_memory("MEM_SRAM_B0")["memory"]["sub_bank_count"]["value"] = 0
    service.get_controller("CTRL_SRAM_0")["memory_ids"].clear()
    assert service.get_memory("MEM_SRAM_B0") == data
    assert len(service.get_controller("CTRL_SRAM_0")["memory_ids"]) == 4


def test_optional_detail_catalog_contains_only_related_declarations(copied_reports):
    memory_url = f"{BASE}/memories/MEM_SRAM_B0"
    original = client.get(memory_url).json()
    response = client.get(memory_url, params={"include_catalog": "true"})
    assert response.status_code == 200
    extended = response.json()
    doc = json.loads((copied_reports / PROFILE).read_bytes())

    assert extended.pop("architecture") == doc["architecture"]
    declarations = extended.pop("algorithms")
    controller = original["controller"]
    ids = set(controller["supported_algorithm_ids"]["value"] + controller["provisional_algorithm_ids"]["value"])
    ids.update(row["algorithm_id"]["value"] for row in original["timing"])
    assert ids and declarations == {key: doc["algorithms"][key] for key in ids}
    assert extended == original
    assert set(original) == {"memory", "controller", "timing", "power_profiles"}
    assert client.get(f"{BASE}/memories/NO_MEM", params={"include_catalog": "true"}).status_code == 404


@pytest.mark.parametrize("filename", [SCHEMA, PROFILE, AUDIT])
def test_missing_artifact_is_503_and_does_not_affect_old_apis(copied_reports, filename):
    (copied_reports / filename).unlink()
    response = client.get(BASE)
    assert response.status_code == 503
    assert str(copied_reports) not in response.json()["detail"]
    assert client.get("/api/health").json()["status"] == "ok"
    legacy_inventory = client.get("/api/dataset/memories")
    assert legacy_inventory.status_code == 200
    assert legacy_inventory.json()[0]["mem_id"] == "MEM0000"
    scenarios = client.get("/api/scheduling/pmic/scenarios")
    assert scenarios.status_code == 200
    assert any(row["scenario_id"] == "sensitivity_moderate" for row in scenarios.json())
    assert client.get("/api/techniques/march-timing").status_code == 200


def test_changes_to_cached_artifacts_fail_sha_validation(copied_reports):
    raw = (copied_reports / PROFILE).read_bytes()
    assert client.get(BASE).status_code == 200
    (copied_reports / PROFILE).write_bytes(raw + b"\n")
    result = client.get(f"{BASE}/memories")
    assert result.status_code == 503 and "SHA-256" in result.json()["detail"]
    (copied_reports / PROFILE).write_bytes(raw)
    assert client.get(BASE).status_code == 200


@pytest.mark.parametrize("case", ["schema", "version", "id", "controller_ref", "algorithm_ref", "duplicate_timing"])
def test_schema_versions_and_reference_checks_with_valid_hash(copied_reports, case):
    document = json.loads((copied_reports / PROFILE).read_bytes())
    memory = document["memories"]["MEM_SRAM_B0"]
    if case == "schema":
        memory["sub_bank_count"]["value"] = 1  # UNKNOWN must carry null.
    elif case == "version":
        document["architecture"]["dataset_version"]["value"] = "different-dataset"
    elif case == "id":
        memory["memory_id"]["value"] = "MEM_SRAM_B1"
    elif case == "controller_ref":
        memory["controller_id"]["value"] = "UNKNOWN_CONTROLLER"
    elif case == "algorithm_ref":
        document["timing"][0]["algorithm_id"]["value"] = "UNKNOWN_ALGO"
    else:
        document["timing"].append(document["timing"][0])
    _write_profile(copied_reports, document)

    result = client.get(BASE)
    assert result.status_code == 503 and "SHA-256" not in result.json()["detail"]


@pytest.mark.parametrize("case", ["counts", "field_availability", "field_provenance", "unknown_fields", "checks"])
def test_bad_audit_is_503(copied_reports, case):
    audit = json.loads((copied_reports / AUDIT).read_bytes())
    if case == "counts":
        audit["counts"]["memories"] -= 1
    elif case == "field_availability":
        audit["field_availability"]["KNOWN"] -= 1
    elif case == "field_provenance":
        audit["field_provenance"]["SYNTHETIC"] -= 1
    elif case == "unknown_fields":
        audit["unknown_fields"] = []
    else:
        audit["checks"] = []
    (copied_reports / AUDIT).write_text(json.dumps(audit), encoding="utf-8")
    assert client.get(BASE).status_code == 503


def test_invalid_schema_artifact_is_503(copied_reports):
    schema = json.loads((copied_reports / SCHEMA).read_bytes())
    schema["type"] = "not-a-json-schema-type"
    (copied_reports / SCHEMA).write_text(json.dumps(schema), encoding="utf-8")
    assert client.get(BASE).status_code == 503
