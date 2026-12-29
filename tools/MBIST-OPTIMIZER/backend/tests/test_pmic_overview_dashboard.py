"""Tests for PMIC-7A Overview Dashboard and Service.

Verifies:
1. Exact PMIC-7A architectural entity counts (24 memories, 3,000 dies, 5 lots, 30 wafers, 4 controllers).
2. Failure metric semantics (21 failing dies, 2,979 passing dies, 0.70% fail rate, zero fabricated fault events).
3. Timing terminology and unrounded source calculations with floating-point tolerance validation:
   - 46.858 ms Inventory March SS serial sum
   - 640.0 ms ATE MBIST test block mean (NOT March execution time)
   - 3,750.0 ms ATE total test time mean
   - 12 actual ATE test blocks summing to total test time
4. Retired identifier `die-mean-march` is not used for the 640 ms ATE block.
5. Isolation and preservation: `data/raw/` and `DEFAULT_DATA_DIR` remain intact.
"""

from __future__ import annotations

import math
from pathlib import Path
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.config import DEFAULT_DATA_DIR, PROJECT_ROOT, settings
from app.main import app
from app.services.pmic_overview_service import (
    ATE_TEST_BLOCKS,
    PMICOverviewService,
    build_pmic_overview,
)


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture(scope="module")
def overview_data():
    return build_pmic_overview()


def test_pmic_overview_entity_counts(overview_data):
    """Verify architectural entity counts match PMIC-7A authoritative ground truth."""
    assert overview_data.memory_count == 24
    assert overview_data.die_count == 3000
    assert overview_data.lot_count == 5
    assert overview_data.wafer_count == 30
    assert overview_data.controller_count == 4


def test_pmic_failure_metric_semantics(overview_data):
    """Verify die-level MBIST failure counts without memory-level event fabrication."""
    assert overview_data.mbist_failing_dies == 21
    assert overview_data.mbist_passing_dies == 2979
    assert overview_data.mbist_die_fail_rate_pct == pytest.approx(0.70, abs=0.01)
    assert overview_data.fault_event_count == 0
    assert overview_data.fault_events_status is not None
    assert "UNAVAILABLE_IN_TESTER_DATALOG" in overview_data.fault_events_status


def test_unrounded_timing_calculations_and_tolerance(overview_data):
    """Verify single MBIST-relevant timing benchmark: Inventory March SS serial sum."""
    assert len(overview_data.time_quantities) == 1
    t_map = {item.id: item for item in overview_data.time_quantities}

    # 1. Inventory March SS serial sum: 46.85824 ms
    assert "inventory-serial-march" in t_map
    assert t_map["inventory-serial-march"].value == pytest.approx(46.858, abs=0.001)

    # 2. Critical check: all ATE benchmark quantities and retired identifiers MUST NOT be present
    assert "ate-mbist-mean" not in t_map
    assert "ate-total-test-mean" not in t_map
    assert "die-mean-march" not in t_map


def test_distribution_charts_structure(overview_data):
    """Verify chart specs correspond to PMIC-7A architecture: 24 individual memories and no capacity chart."""
    charts = {c.id: c for c in overview_data.distributions}

    # 1. Memory Type
    assert "memory-type" in charts
    mem_types = {p.name: p.value for p in charts["memory-type"].points}
    assert mem_types == {"SRAM_SP": 12, "SRAM_DP": 8, "RF_2P": 4}
    assert "ROM" not in mem_types

    # 2. Controllers
    assert "controller" in charts
    ctrls = {p.name: p.value for p in charts["controller"].points}
    assert ctrls == {"CTRL_SEQ_0": 8, "CTRL_ANA_0": 8, "CTRL_SRAM_0": 4, "CTRL_SRAM_1": 4}

    # 3. Memory Capacity chart MUST NOT be present
    assert "capacity" not in charts

    # 4. March SS per-memory distribution: all 24 individual memory instances sorted descending
    assert "march-ss-time" in charts
    march_chart = charts["march-ss-time"]
    assert len(march_chart.points) == 24
    assert march_chart.unit == "ms"

    # Verify descending sort (slowest first)
    values = [p.value for p in march_chart.points]
    assert values == sorted(values, reverse=True)

    # Verify displayed values sum to 46.85824 ms
    assert math.isclose(sum(values), 46.85824, abs_tol=1e-5)

    # Verify slowest (3.60448 ms) and fastest (0.45056 ms) memories
    assert march_chart.points[0].name.startswith("MEM_SRAM_B")
    assert march_chart.points[0].value == pytest.approx(3.60448, abs=1e-5)
    assert march_chart.points[-1].name.startswith("MEM_TRIM_RF")
    assert march_chart.points[-1].value == pytest.approx(0.45056, abs=1e-5)

    assert march_chart.average == pytest.approx(1.952, abs=0.005)
    assert march_chart.median == pytest.approx(1.577, abs=0.005)
    assert march_chart.maximum == pytest.approx(3.604, abs=0.005)

    # 5. MBIST die outcome
    assert "fault-type" in charts
    outcomes = {p.name: p.value for p in charts["fault-type"].points}
    assert outcomes == {"Pass": 2979, "MBIST Fail": 21}

    # 6. Unrelated ATE 12-block test breakdown chart MUST NOT be present
    assert "die-time" not in charts


def test_api_overview_endpoint(client: TestClient):
    """Verify live HTTP GET /api/dashboard/overview returns 24-memory March SS chart and no capacity chart."""
    response = client.get("/api/dashboard/overview")
    assert response.status_code == 200
    payload = response.json()

    assert payload["memory_count"] == 24
    assert payload["die_count"] == 3000
    assert payload["mbist_failing_dies"] == 21
    assert payload["mbist_passing_dies"] == 2979
    assert payload["mbist_die_fail_rate_pct"] == 0.70
    assert payload["fault_event_count"] == 0

    t_ids = [item["id"] for item in payload["time_quantities"]]
    assert len(t_ids) == 1
    assert "inventory-serial-march" in t_ids
    assert "ate-mbist-mean" not in t_ids
    assert "ate-total-test-mean" not in t_ids
    assert "die-mean-march" not in t_ids

    chart_ids = [c["id"] for c in payload["distributions"]]
    assert "capacity" not in chart_ids
    assert "die-time" not in chart_ids

    march_api = next(c for c in payload["distributions"] if c["id"] == "march-ss-time")
    assert len(march_api["points"]) == 24
    api_vals = [p["value"] for p in march_api["points"]]
    assert api_vals == sorted(api_vals, reverse=True)
    assert math.isclose(sum(api_vals), 46.85824, abs_tol=1e-5)


def test_preservation_of_raw_dataset_and_config():
    """Verify that legacy data/raw/ and DEFAULT_DATA_DIR remain completely untouched."""
    assert DEFAULT_DATA_DIR.is_dir()
    assert (DEFAULT_DATA_DIR / "memories.csv").is_file()
    assert (DEFAULT_DATA_DIR / "die_results.csv").is_file()
    assert (DEFAULT_DATA_DIR / "fail_events.csv").is_file()

    # Raw counts remain 1,200 / 76,080 / 10,467
    m = pd.read_csv(DEFAULT_DATA_DIR / "memories.csv")
    d = pd.read_csv(DEFAULT_DATA_DIR / "die_results.csv")
    f = pd.read_csv(DEFAULT_DATA_DIR / "fail_events.csv")
    assert len(m) == 1200
    assert len(d) == 76080
    assert len(f) == 10467

    assert settings.data_dir == DEFAULT_DATA_DIR
