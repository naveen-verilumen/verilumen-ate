"""Unit and integration tests for Technique 2 Stage 7B Scope B API endpoints.

Tests:
1. GET /api/fault-risk/process-a returns 200 OK and valid ProcessAResult.
2. GET /api/fault-risk/process-b returns 200 OK and valid ProcessBResult.
3. GET /api/fault-risk/simulator-scope returns 200 OK and valid SimulatorScopeEvidence.
4. GET /api/fault-risk/dashboard returns 200 OK and valid ScopeBDashboardResponse.
5. Strict separation: Process A and Process B rates are segregated, no combined rates exist.
6. Anti-combination invariants: no escape DPPM calculation, no Y * lambda multiplication.
7. Verification of all five mandatory Stage 7B Phase 1.7 UI disclosures.
8. Query parameter bounds validation.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.techniques.fault_risk.schemas import (
    ScopeBDashboardResponse,
    ScopeBMandatoryDisclosures,
    SimulatorScopeEvidence,
)


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


def test_process_a_endpoint_returns_valid_payload(client: TestClient) -> None:
    response = client.get("/api/fault-risk/process-a")
    assert response.status_code == 200
    data = response.json()

    assert data["pipeline_status"] == "success"

    # OUT-01 assertions
    diag = data["diagnostics_out01"]
    assert diag["total_dies"] == 76080
    assert diag["affected_dies_march"] == 8566
    assert diag["process_a_events"] == 10272
    assert diag["total_sram_memories"] == 1143
    assert diag["rom_memories_excluded"] == 57
    assert round(diag["die_level_dispersion_ratio"], 3) == 1.349
    assert round(diag["wafer_level_dispersion_ratio"], 2) == 19.08
    assert round(diag["lot_level_dispersion_ratio"], 2) == 129.81

    # OUT-02 assertions
    alloc = data["allocation_out02"]
    assert alloc["total_events"] == 10272
    assert alloc["hd_total_events"] == 6638
    assert alloc["hc_total_events"] == 3634
    assert len(alloc["allocations"]) == 8

    # OUT-03 assertions
    estimates = data["estimates_out03"]["estimates"]
    assert len(estimates) == 16  # 8 fault types * 2 subpopulations (HD and HC)
    subpops = {item["subpopulation"] for item in estimates}
    assert subpops == {"HD", "HC"}
    assert "Overall" not in subpops  # Strict Phase 1.7 contract check

    # Disclosures check
    disclosures = data["disclosures"]
    assert "synthetic generator data" in disclosures["synthetic_data"]
    assert "marginal Poisson-Gamma working model" in disclosures["working_model"]


def test_process_b_endpoint_returns_valid_payload(client: TestClient) -> None:
    response = client.get("/api/fault-risk/process-b")
    assert response.status_code == 200
    data = response.json()

    assert data["pipeline_status"] == "success"

    # OUT-04 assertions
    diag = data["diagnostics_out04"]
    assert diag["total_simulated_dies"] == 76080
    assert diag["dynamic_event_dies"] == 195
    assert diag["max_events_per_die"] == 1
    stats = diag["stats"]
    assert round(stats["events_per_million_dies"], 1) == 2563.1
    assert round(stats["posterior_mean_per_million"], 2) == 2569.63
    assert round(stats["ci_lower_95_per_million"], 2) == 2222.44
    assert round(stats["ci_upper_95_per_million"], 2) == 2941.59
    assert round(stats["ucb_95_per_million"], 2) == 2878.78

    # OUT-05 assertions
    alloc = data["allocation_out05"]
    assert alloc["total_events"] == 195
    assert alloc["drdf_count"] == 132
    assert round(alloc["drdf_share_percent"], 1) == 67.7
    assert alloc["rdf_count"] == 63
    assert round(alloc["rdf_share_percent"], 1) == 32.3

    # OUT-06 assertions
    sec_hd = data["secondary_hd_out06"]
    assert sec_hd["dynamic_event_count"] == 195
    assert round(sec_hd["events_per_million_hd_ref_memories"], 3) == 3.465
    assert sec_hd["metric_label"] == "Secondary descriptive allocation rate only"


def test_simulator_scope_endpoint_returns_valid_payload(client: TestClient) -> None:
    response = client.get("/api/fault-risk/simulator-scope")
    assert response.status_code == 200
    data = response.json()

    assert data["supported_memory_sizes"] == [4, 8, 12, 16]
    assert data["supported_word_width_bits"] == 1
    assert data["supported_ports"] == 1
    assert data["supported_algorithms"] == ["MATS+", "March C-", "March SS"]

    # Detection matrix: 6 supported fault models
    matrix = data["detection_matrix"]
    assert len(matrix) == 6
    fault_types = [item["fault_type"] for item in matrix]
    assert fault_types == ["SAF", "TF", "RDF", "DRDF", "WDF", "CFid"]

    # Architectural ledger: 0 of 1,200 qualifying memories
    ledger = data["architectural_ledger"]
    assert ledger["total_inventory_memories"] == 1200
    assert ledger["qualifying_inventory_memories"] == 0
    assert ledger["qualifying_share_percent"] == 0.0
    assert "ADF (675 events)" in ledger["unmodeled_fault_classes"]
    assert "CFin (888 events)" in ledger["unmodeled_fault_classes"]


def test_dashboard_endpoint_returns_segregated_payload(client: TestClient) -> None:
    response = client.get("/api/fault-risk/dashboard")
    assert response.status_code == 200
    data = response.json()

    assert data["pipeline_status"] == "success"
    assert "process_a" in data
    assert "process_b" in data
    assert "simulator_scope" in data
    assert "disclosures" in data

    # Verify all 5 mandatory UI disclosures are present in response
    disc = data["disclosures"]
    assert "synthetic and generated by the project's data generator" in disc["dataset_disclosure"]
    assert "marginal Poisson working model" in disc["process_a_disclosure"]
    assert "synthetic die-level dynamic-event process" in disc["process_b_disclosure"]
    assert "deterministic demonstrations on validated toy configurations" in disc["simulator_disclosure"]
    assert "does not calculate measured silicon DPPM or inventory-level algorithm escape DPPM" in disc["risk_disclosure"]


def test_anti_combination_and_prohibited_metrics(client: TestClient) -> None:
    """Verify that no combined posterior rate or escape DPPM is produced."""
    response = client.get("/api/fault-risk/dashboard")
    data = response.json()

    # OUT-08 prohibition: no combined rate fields
    assert "combined_rate" not in data
    assert "total_occurrence_dppm" not in data
    assert "combined_posterior" not in data

    # PROHIB-01 through PROHIB-03: no escape risk calculation
    assert "escape_dppm" not in data
    assert "test_escapes" not in data
    assert "measured_silicon_dppm" not in data

    # Check schemas module directly
    from app.techniques import fault_risk
    assert not hasattr(fault_risk, "calculate_escape_dppm")
    assert not hasattr(fault_risk, "compute_combined_rate")


def test_query_parameter_validation(client: TestClient) -> None:
    # Invalid negative prior_alpha should be rejected
    response = client.get("/api/fault-risk/process-a?prior_alpha=-1.0")
    assert response.status_code == 422

    response = client.get("/api/fault-risk/process-b?prior_beta=0.0")
    assert response.status_code == 422


def test_exact_simulator_scope_enforcement_fail_closed(client: TestClient) -> None:
    """Verify that the retained simulator-scope evidence stays limited to N in (4, 8, 12, 16), W=1, P=1."""
    # Check API response explicitly communicates exact scope
    response = client.get("/api/fault-risk/simulator-scope")
    data = response.json()
    assert data["supported_memory_sizes"] == [4, 8, 12, 16]
    assert data["supported_word_width_bits"] == 1
    assert data["supported_ports"] == 1
    assert "N in {4, 8, 12, 16}" in data["architectural_ledger"]["disclaimer"]

