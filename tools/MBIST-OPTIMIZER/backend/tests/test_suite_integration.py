import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core import spa
from app.core.config import PROJECT_ROOT
from app.core.service import (
    AGENT_ID,
    CSP,
    HOST,
    is_allowed_cors_origin,
    load_service_config,
)
from app.main import app, create_app

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROFILE = "/api/memory-profiles/PMIC-7A-SYNTH-V1.2/1.0.0-generated-v1.2/memories"


@pytest.fixture(scope="module")
def suite_client():
    config = load_service_config({"MBIST_SUITE_MODE": "1", "MBIST_PORT": "18088"})
    with TestClient(create_app(config)) as client:
        yield client


def _has_exact_origin(origins: tuple[str, ...], candidate: str) -> bool:
    return is_allowed_cors_origin(candidate, origins)


def test_standalone_defaults():
    config = load_service_config({})
    assert HOST == "127.0.0.1"
    assert not config.suite_mode
    assert config.launch_port() == 8088
    assert config.vite_port == 5188
    assert _has_exact_origin(config.cors_origins, "http://127.0.0.1:3000")
    assert _has_exact_origin(config.cors_origins, "http://localhost:5188")
    assert not _has_exact_origin(config.cors_origins, "http://localhost:5173")


def test_suite_mode_defaults_to_assigned_port():
    config = load_service_config({"VERILUMEN_UNIFIED": "1"})
    assert config.suite_mode
    assert config.port == 8012
    assert config.launch_port() == 8012
    assert config.vite_port is None
    assert _has_exact_origin(config.cors_origins, "http://127.0.0.1:3000")
    assert _has_exact_origin(config.cors_origins, "http://localhost:3000")
    override = load_service_config({"VERILUMEN_UNIFIED": "1", "MBIST_PORT": "18088"})
    assert override.port == 18088
    assert override.launch_port() == 18088
    assert not load_service_config({"VERILUMEN_UNIFIED": "1", "MBIST_SUITE_MODE": "0"}).suite_mode


@pytest.mark.parametrize("value", ["80", "70000", "abc"])
def test_invalid_port_is_rejected(value):
    with pytest.raises(ValueError):
        load_service_config({"MBIST_PORT": value})


def test_extra_cors_origins():
    config = load_service_config(
        {
            "VERILUMEN_CORS_ORIGINS": (
                "https://ate.example.com,"
                "HTTPS://UPPER.Example.COM:443,"
                "http://plain.example.com:80,"
                "https://ate.example.com:8443,"
                "http://[::1]:3000"
            )
        }
    )
    assert _has_exact_origin(config.cors_origins, "https://ate.example.com")
    assert _has_exact_origin(config.cors_origins, "https://upper.example.com")
    assert _has_exact_origin(config.cors_origins, "http://plain.example.com")
    assert _has_exact_origin(config.cors_origins, "https://ate.example.com:8443")
    assert _has_exact_origin(config.cors_origins, "http://[::1]:3000")
    assert any(origin == "https://ate.example.com" for origin in config.cors_origins)
    assert any(origin == "https://upper.example.com" for origin in config.cors_origins)
    assert any(origin == "http://plain.example.com" for origin in config.cors_origins)

    invalid_origins = (
        "*",
        "https://*.example.com",
        "null",
        "https://example.com/path",
        "https://ate.example.com/",
        "https://ate.example.com?q=1",
        "https://ate.example.com?",
        "https://ate.example.com#frag",
        "https://ate.example.com#",
        "https://user:pass@ate.example.com",
        "https://user@ate.example.com",
        "https://:secret@ate.example.com",
        "https://ate.example.com:0",
        "https://ate.example.com:65536",
        "https://ate.example.com:abc",
        "https://ate.example.com:-1",
        "https://ate.example.com:",
        "ftp://ate.example.com",
        "ws://ate.example.com",
        "javascript:alert(1)",
        "file:///etc/passwd",
        "https://",
        "https://:8443",
        "https://.ate.example.com",
        "https://ate..example.com",
        "https://ate.example.com.",
        "https://ate_example.com",
        "https://127.0.0.999",
        "ate.example.com",
    )
    for bad in invalid_origins:
        with pytest.raises(ValueError, match="VERILUMEN_CORS_ORIGINS"):
            load_service_config({"VERILUMEN_CORS_ORIGINS": bad})


def test_health_and_security_headers():
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "agent": AGENT_ID}
    assert response.headers["content-security-policy"] == CSP
    assert response.headers["x-content-type-options"] == "nosniff"


def test_cors_allows_only_listed_origins():
    config = load_service_config(
        {"VERILUMEN_CORS_ORIGINS": "HTTPS://ATE.Example.COM:443,https://ate.example.com:8443"}
    )
    client = TestClient(create_app(config))
    for origin in ("http://127.0.0.1:3000", "https://ate.example.com", "https://ate.example.com:8443"):
        allowed = client.get("/health", headers={"Origin": origin})
        assert allowed.headers["access-control-allow-origin"] == origin
        assert is_allowed_cors_origin(origin, config.cors_origins) is True

    spoofed_or_disallowed = (
        "http://localhost:5173",
        "https://evil.example.com",
        "https://ate.example.com.attacker.com",
        "https://attacker-ate.example.com",
        "http://ate.example.com",
        "https://ate.example.com:9443",
        "https://user:pass@ate.example.com",
        "https://:secret@ate.example.com",
        "https://ate.example.com/path",
        "https://ate.example.com:abc",
        "ftp://ate.example.com",
        "null",
    )
    for origin in spoofed_or_disallowed:
        denied = client.get("/health", headers={"Origin": origin})
        assert "access-control-allow-origin" not in denied.headers
        assert is_allowed_cors_origin(origin, config.cors_origins) is False


def test_suite_mode_serves_scoped_features(suite_client):
    for path in ("/api/dashboard/overview", "/api/fault-risk/pmic-dies", "/api/fault-risk/experimental-mbist-events", PROFILE):
        assert suite_client.get(path).status_code == 200, path
    schedule = suite_client.post("/api/scheduling/pmic/recommend", json={"power_limit_mw": 11})
    assert schedule.status_code == 200
    assert schedule.json()["is_feasible"] is True
    cycle = suite_client.post(
        "/api/scheduling/pmic/cycle-power/analyze",
        json={"power_limit_mw": 11, "schedule": schedule.json()["recommended_schedule"]},
    )
    assert cycle.status_code == 200
    assert cycle.json()["is_feasible"] is True


def test_suite_mode_omits_mutating_routes(suite_client):
    for method, path in (
        ("post", "/api/scheduling/train"),
        ("post", "/api/scheduling/models/promote"),
        ("post", "/api/scheduling/models/rollback"),
        ("post", "/api/scheduling/cpsat"),
        ("put", "/api/scheduling/constraints/power-cap"),
        ("get", "/api/fault-risk/dashboard"),
    ):
        assert getattr(suite_client, method)(path).status_code in (404, 405), path
    assert "/api/scheduling/train" in app.openapi()["paths"]
    assert "/api/scheduling/train" not in suite_client.app.openapi()["paths"]


def test_suite_mode_does_not_import_torch():
    code = "import sys; import app.main; assert 'torch' not in sys.modules"
    subprocess.run([sys.executable, "-c", code], cwd=BACKEND_DIR, check=True, env={**os.environ, "MBIST_SUITE_MODE": "1"})


def test_tto_metrics_are_derived_from_scheduler(suite_client):
    body = suite_client.get("/api/tto/optimization").json()
    assert body["block_id"] == "mbist"
    assert body["source"] == "demo"
    assert body["status"] == "ok"
    assert body["escape_risk_ppm"] is None
    assert body["is_synthetic"] is True
    assert body["saved_ms"] == pytest.approx(body["baseline_ms"] - body["optimized_ms"], abs=1e-4)
    infeasible = suite_client.get("/api/tto/optimization", params={"scenario_id": "core_throttled_4mw"}).json()
    assert infeasible["status"] == "infeasible"
    assert infeasible["optimized_ms"] is None and infeasible["saved_ms"] is None
    assert suite_client.get("/api/tto/optimization", params={"scenario_id": "unknown"}).status_code == 422


@pytest.mark.parametrize("shared", [True, False])
def test_spa_mount(tmp_path, monkeypatch, shared):
    dist = tmp_path / "frontend" / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>spa</html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("1", encoding="utf-8")
    mount = spa._shared_mount(PROJECT_ROOT) if shared else None
    if shared and mount is None:
        pytest.skip("verilumen_spa is not available outside the monorepo")
    monkeypatch.setattr(spa, "_shared_mount", lambda _root: mount)
    target = FastAPI()
    assert spa.mount_frontend(target, tmp_path)
    client = TestClient(target)
    assert client.get("/").text == "<html>spa</html>"
    assert client.get("/scheduling").text == "<html>spa</html>"
    assert client.get("/assets/app.js").status_code == 200
    assert client.get("/api/missing").status_code == 404
    assert client.get("/health").status_code == 404


def test_engine_shutdown_waits_for_training():
    from app.api.scheduling_engine import get_engine
    from app.core.config import settings
    from app.core.errors import SchedulingError

    engine = type(get_engine())(settings)
    release = threading.Event()
    engine._training_thread = threading.Thread(target=release.wait, daemon=True)
    engine._training_thread.start()
    assert engine.shutdown(0.01) is False
    with pytest.raises(SchedulingError, match="shutting down"):
        engine.start_training("configured", None, None, None)
    release.set()
    assert engine.shutdown(2) is True
