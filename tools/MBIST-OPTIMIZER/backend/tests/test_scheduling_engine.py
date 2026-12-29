"""Technique 1 scheduling engine tests. They use the real inventory or a small in-memory frame."""

from __future__ import annotations

import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, settings
from app.core.errors import SchedulingError
from app.data.loader import DatasetBundle
from app.main import app
from app.techniques.scheduling.baselines import ALGORITHMS, pack
from app.techniques.scheduling.cpsat import refine_schedule
from app.techniques.scheduling.environment import SchedulingEnv
from app.techniques.scheduling.graph import EDGE_TYPES, build_memory_graph, validate_graph
from app.techniques.scheduling.inventory import NUMERIC_FEATURES, Inventory
from app.techniques.scheduling.metrics import evaluate_schedule
from app.techniques.scheduling.ppo import PPOConfig, generate_ppo_schedule, train_policies
from app.techniques.scheduling.scenarios import resolve_scenario
from app.techniques.scheduling.constraints import ConstraintStore, default_constraints


def _row(mem_id, duration, power, controller, zone, x=0.0, y=0.0, domain="PD0"):
    return {
        "mem_id": mem_id,
        "mem_type": "SRAM_SP",
        "bitcell": "HC",
        "words": 128,
        "width_bits": 32,
        "total_bits": 4096,
        "ports": 1,
        "test_clock_mhz": 100.0,
        "test_power_mw": power,
        "march_ss_time_us": duration,
        "x_mm": x,
        "y_mm": y,
        "spare_rows": 1,
        "spare_cols": 1,
        "has_repair": 1,
        "power_domain": domain,
        "irdrop_zone": zone,
        "controller_id": controller,
    }


def _frame(rows):
    return pd.DataFrame(rows)


def _rules(cap=None, controller=False, zones=None, status=None):
    stored = default_constraints()
    if cap is not None:
        stored.global_power_cap_mw = cap
        stored.global_power_cap_status = status or "experimental_assumption"
        stored.global_power_cap_origin = "Test overlay. Not a silicon limit."
    stored.controller_constraint_enabled = controller
    stored.zone_limits_mw = dict(zones or {})
    return resolve_scenario(stored, "configured")


def _real_inventory():
    return Inventory(pd.read_csv(settings.data_dir / "memories.csv"))


def test_graph_on_the_real_inventory():
    inventory = _real_inventory()
    graph = build_memory_graph(inventory, knn_k=8)
    assert inventory.n == 1200
    assert graph.n == 1200
    assert graph.issues == []
    assert graph.numeric.shape == (1200, len(NUMERIC_FEATURES))
    assert set(graph.edge_counts()) == set(EDGE_TYPES)
    assert all(count > 0 for count in graph.edge_counts().values())
    assert validate_graph(graph) == []
    varying = graph.numeric_std > 1e-8
    assert abs(graph.numeric[:, varying].mean()) < 1e-6
    tampered = build_memory_graph(inventory, knn_k=8)
    tampered.edge_index[0, 0] = 5000
    assert any("valid node" in issue for issue in validate_graph(tampered))


def test_invalid_inventory_is_reported_and_not_repaired():
    rows = [_row("M1", 10, 1, "C0", "Z0"), _row("M1", 12, 1, "C1", "Z0")]
    duplicate = Inventory(_frame(rows))
    assert any("Duplicate" in issue for issue in duplicate.issues)
    missing = _frame(rows).drop(columns=["test_power_mw"])
    assert any("test_power_mw" in issue for issue in Inventory(missing).issues)
    invalid_power = _frame([_row("M1", 10, -1, "C0", "Z0"), _row("M2", 10, 1, "C1", "Z0")])
    assert any("non-negative" in issue for issue in Inventory(invalid_power).issues)
    graph = build_memory_graph(duplicate)
    assert graph.issues


def test_pointer_mask_blocks_scheduled_and_illegal_memories():
    inventory = Inventory(
        _frame(
            [
                _row("M1", 10, 6, "C0", "Z0", 0, 0),
                _row("M2", 9, 6, "C0", "Z0", 1, 0),
                _row("M3", 4, 1, "C1", "Z1", 2, 0),
            ]
        )
    )
    rules = _rules(cap=10, controller=True)
    env = SchedulingEnv(inventory, rules)
    env.reset()
    assert env.mask()[:3].tolist() == [True, True, True]
    assert bool(env.mask()[-1]) is False
    env.step(0)
    mask = env.mask()
    assert mask[0] is False or bool(mask[0]) is False
    assert bool(mask[1]) is False
    assert bool(mask[2]) is True
    observation, reward, done, info = env.step(1)
    assert info["rejected"] is True
    assert reward == -1.0
    assert observation["current_session"] == ["M1"]
    assert done is False


def test_session_construction_schedules_every_memory_once():
    inventory = _real_inventory()
    rules = _rules()
    for algorithm in ALGORITHMS:
        sessions, omitted, _elapsed = pack(inventory, rules, algorithm)
        assigned = [index for session in sessions for index in session]
        assert omitted == []
        assert sorted(assigned) == list(range(inventory.n))
        assert len(assigned) == len(set(assigned))


def test_baselines_respect_a_power_cap_and_differ():
    inventory = Inventory(
        _frame(
            [
                _row("M1", 10, 6, "C0", "Z0"),
                _row("M2", 9, 6, "C1", "Z0"),
                _row("M3", 8, 4, "C2", "Z1"),
                _row("M4", 3, 4, "C3", "Z1"),
                _row("M5", 2, 6, "C4", "Z1"),
            ]
        )
    )
    rules = _rules(cap=10)
    for algorithm in ("memory_id_first_fit", "first_fit_decreasing", "longest_processing_time"):
        sessions, omitted, _elapsed = pack(inventory, rules, algorithm)
        assert omitted == []
        for session in sessions:
            assert float(inventory.power_mw[session].sum()) <= 10 + 1e-9
    first = pack(inventory, rules, "memory_id_first_fit")[0]
    longest = pack(inventory, rules, "longest_processing_time")[0]
    assert first != longest


def test_controller_and_zone_constraints_are_enforced():
    inventory = Inventory(
        _frame(
            [
                _row("M1", 10, 3, "C0", "Z0"),
                _row("M2", 8, 3, "C0", "Z0"),
                _row("M3", 6, 3, "C1", "Z1"),
            ]
        )
    )
    controller_rules = _rules(cap=20, controller=True)
    sessions, omitted, _elapsed = pack(inventory, controller_rules, "memory_id_first_fit")
    assert omitted == []
    for session in sessions:
        assert len({inventory.controller[index] for index in session}) == len(session)
    zone_rules = _rules(cap=20, zones={"Z0": 4})
    sessions, omitted, _elapsed = pack(inventory, zone_rules, "memory_id_first_fit")
    assert omitted == []
    for session in sessions:
        zone_power = float(sum(inventory.power_mw[index] for index in session if inventory.zone[index] == "Z0"))
        assert zone_power <= 4 + 1e-9


def test_unset_cap_is_not_power_validated():
    inventory = Inventory(_frame([_row("M1", 5, 1, "C0", "Z0"), _row("M2", 4, 1, "C1", "Z0")]))
    rules = _rules()
    sessions, omitted, elapsed = pack(inventory, rules, "memory_id_first_fit")
    metrics = evaluate_schedule(sessions, omitted, inventory, rules, "memory_id_first_fit", elapsed)
    assert metrics["power_validation"] == "not_validated"
    assert metrics["power_constrained_feasibility_claimed"] is False
    assert metrics["zone_power_violations"] is None
    assert metrics["savings_compared_with"] == "serial_inventory_march_ss"
    assert metrics["not_compared_with"] == ["die_mean_t_march_ms", "die_mean_t_total_baseline_ms"]
    assert metrics["total_sessions"] == 1
    assert metrics["inventory_makespan_us"] == 5


def test_infeasible_memory_is_left_unscheduled():
    inventory = Inventory(_frame([_row("M1", 5, 8, "C0", "Z0"), _row("M2", 4, 1, "C1", "Z0")]))
    rules = _rules(cap=3)
    sessions, omitted, elapsed = pack(inventory, rules, "memory_id_first_fit")
    metrics = evaluate_schedule(sessions, omitted, inventory, rules, "memory_id_first_fit", elapsed)
    assert metrics["feasible"] is False
    assert "M1" in metrics["unscheduled_memory_ids"]
    assert metrics["unscheduled_memory_count"] == 1
    assigned = [mem_id for session in metrics["sessions"] for mem_id in session["memory_ids"]]
    assert "M1" not in assigned


def test_environment_closes_a_session_and_exposes_state():
    inventory = Inventory(_frame([_row("M1", 10, 1, "C0", "Z0"), _row("M2", 4, 1, "C1", "Z1")]))
    env = SchedulingEnv(inventory, _rules(cap=10))
    observation = env.reset()
    assert set(observation) >= {
        "current_session",
        "remaining_memories",
        "selected_memory_features",
        "current_session_power_mw",
        "current_controller_usage",
        "configured_zone_power_mw",
        "schedule_state",
    }
    env.step(0)
    assert env.observation()["current_session_power_mw"] == 1
    _observation, reward, done, info = env.step(inventory.n)
    assert info["action"] == "close_session"
    assert done is False
    assert reward < 0
    assert env.observation()["schedule_state"] == [["M1"]]


def test_ppo_training_is_reproducible_on_a_small_inventory(tmp_path):
    inventory = Inventory(
        _frame(
            [
                _row("M1", 10, 2, "C0", "Z0", 0, 0),
                _row("M2", 8, 2, "C1", "Z0", 1, 0),
                _row("M3", 6, 2, "C2", "Z1", 0, 1),
                _row("M4", 4, 2, "C3", "Z1", 1, 1),
            ]
        )
    )
    rules = _rules(cap=5, controller=True)
    config = PPOConfig(seeds=[3], updates=1, episodes_per_update=1, ppo_epochs=1, knn_k=2)

    def trained(directory):
        train_policies(inventory, rules, config, directory)
        checkpoint = directory / "ppo_configured_seed3.pt"
        sessions, omitted, _elapsed = generate_ppo_schedule(inventory, rules, checkpoint, greedy=True)
        return [[inventory.mem_id[index] for index in session] for session in sessions], omitted

    first_sessions, first_omitted = trained(tmp_path / "a")
    second_sessions, second_omitted = trained(tmp_path / "b")
    assert first_sessions == second_sessions
    assert first_omitted == second_omitted
    assigned = [mem_id for session in first_sessions for mem_id in session]
    assert sorted(assigned) == ["M1", "M2", "M3", "M4"]
    assert len(assigned) == len(set(assigned))


def test_cpsat_improves_a_weak_schedule_and_reports_infeasibility():
    inventory = Inventory(
        _frame(
            [
                _row("M1", 10, 1, "C0", "Z0"),
                _row("M2", 1, 1, "C1", "Z1"),
                _row("M3", 10, 1, "C2", "Z0"),
                _row("M4", 1, 1, "C3", "Z1"),
            ]
        )
    )
    rules = _rules(cap=2)
    sessions, omitted, elapsed = pack(inventory, rules, "memory_id_first_fit")
    before = evaluate_schedule(sessions, omitted, inventory, rules, "memory_id_first_fit", elapsed)
    outcome = refine_schedule(sessions, omitted, inventory, rules, time_limit_s=2.0)
    after = evaluate_schedule(outcome["sessions"], outcome["omitted"], inventory, rules, "cpsat", outcome["elapsed_s"], outcome["solver_status"])
    assert before["inventory_makespan_us"] == 20
    assert after["feasible"] is True
    assert after["inventory_makespan_us"] <= before["inventory_makespan_us"]
    assert after["solver_status"] in {"OPTIMAL", "FEASIBLE"}
    assert after["duplicate_memory_count"] == 0
    assert after["unscheduled_memory_count"] == 0
    blocked = Inventory(_frame([_row("M1", 5, 5, "C0", "Z0")]))
    refused = refine_schedule([[0]], [], blocked, _rules(cap=1), time_limit_s=1.0)
    assert refused["solver_status"] == "INFEASIBLE"
    assert refused["adopted"] is False


def test_real_experimental_scenario_matches_the_shared_rules(tmp_path):
    path = settings.constraints_path
    before = path.read_text(encoding="utf-8")
    store = ConstraintStore(path)
    rules = resolve_scenario(store.load(), "experimental_power_and_controller")
    inventory = _real_inventory()
    sessions, omitted, elapsed = pack(inventory, rules, "memory_id_first_fit")
    metrics = evaluate_schedule(sessions, omitted, inventory, rules, "memory_id_first_fit", elapsed)
    loads = inventory.controller
    busiest = max(loads.count(controller) for controller in set(loads))
    assert omitted == []
    assert metrics["feasible"] is True
    assert metrics["total_sessions"] >= busiest
    assert metrics["maximum_session_power_mw"] <= 171.179
    assert metrics["controller_conflicts"] == 0
    assert metrics["power_validation"] == "enforced"
    assert metrics["savings_compared_with"] == "serial_inventory_march_ss"
    assert metrics["serial_baseline_ms"] == pytest.approx(78.604, abs=0.001)
    assert path.read_text(encoding="utf-8") == before
    assert rules.file_modified is False
    ffd, ffd_omitted, ffd_elapsed = pack(inventory, rules, "first_fit_decreasing")
    ffd_metrics = evaluate_schedule(ffd, ffd_omitted, inventory, rules, "first_fit_decreasing", ffd_elapsed)
    assert ffd_metrics["inventory_makespan_ms"] < metrics["inventory_makespan_ms"]
    assert tmp_path is not None


def test_scheduling_apis(tmp_path):
    client = TestClient(app)
    graph = client.get("/api/scheduling/graph").json()
    assert graph["node_count"] == 1200
    assert graph["validation_ok"] is True
    assert graph["measured_silicon_power"] is False
    power = client.get("/api/scheduling/power-model").json()
    assert power["status"] == "unavailable"
    assert power["model_trained"] is False
    status = client.get("/api/scheduling/train/status").json()
    assert status["state"] in {"idle", "running", "completed", "failed"}
    assert status["production_generalization_claimed"] is False
    before = settings.constraints_path.read_text(encoding="utf-8")
    comparison = client.post("/api/scheduling/baselines", json={"scenario_id": "configured"}).json()
    assert settings.constraints_path.read_text(encoding="utf-8") == before
    assert comparison["die_metrics_not_used_for_savings"] is True
    labels = comparison["algorithms"][0]["labels"]
    assert "power_not_validated" in labels
    assert comparison["algorithms"][0]["power_constrained_feasibility_claimed"] is False
    unknown = client.post("/api/scheduling/baselines", json={"scenario_id": "approved_silicon"})
    assert unknown.status_code == 422
    missing = client.post("/api/scheduling/ppo/schedule", json={"scenario_id": "configured", "seed": 12345})
    assert missing.status_code == 422
    details = client.get("/api/scheduling/schedules/serial").json()
    assert details["metrics"]["percent_time_saved"] == pytest.approx(0.0, abs=0.02)
    assert len(details["assignments"]) == 1200 or details["metrics"]["unscheduled_memory_count"] > 0
    assert details["assignments"][0]["mem_type"]
    assert tmp_path is not None


def test_graph_view_is_a_sample_and_saved_training_is_labeled(tmp_path):
    client = TestClient(app)
    before = settings.constraints_path.read_text(encoding="utf-8")
    view = client.get("/api/scheduling/graph/view?max_nodes=40&max_edges_per_type=15&seed=7").json()
    assert view["scheduler_graph_unchanged"] is True
    assert view["display_only"] is True
    assert view["node_count_in_engine"] == 1200
    assert view["displayed_node_count"] == 40
    assert view["measured_silicon_power"] is False
    indexes = {node["index"] for node in view["nodes"]}
    assert len(indexes) == 40
    for edge in view["edges"]:
        assert edge["source"] in indexes
        assert edge["target"] in indexes
        assert edge["edge_type"] in view["edge_counts_in_engine"]
    unknown = client.get("/api/scheduling/graph/view?edge_types=not_an_edge")
    assert unknown.status_code == 422
    history_dir = settings.reports_dir / "technique1"
    before_histories = {path.name: path.read_bytes() for path in history_dir.glob("ppo_*_history.json")}
    saved = client.get("/api/scheduling/train/saved").json()
    after_histories = {path.name: path.read_bytes() for path in history_dir.glob("ppo_*_history.json")}
    assert after_histories == before_histories
    assert saved["production_generalization_claimed"] is False
    experimental = next(row for row in saved["records"] if row["scenario_id"] == "experimental_power_and_controller")
    assert experimental["history"]
    required = {"seed", "update", "episode", "reward", "makespan_ms", "sessions", "feasible", "constraint_violations"}
    assert all(item["metric_kind"] == "sampled_training_episode" for item in experimental["history"])
    assert all(required <= set(item) for item in experimental["history"])
    assert all(item.get("metric_kind") != "sampled_training_episode" for item in experimental.get("update_metrics", []))
    shipped = client.post("/api/scheduling/baselines", json={"scenario_id": "shipped_default"}).json()
    assert settings.constraints_path.read_text(encoding="utf-8") == before
    assert shipped["scenario"]["power_cap_mw"] is None
    assert all(row["scenario_id"] == "shipped_default" for row in shipped["algorithms"])
    assert all(row["power_validation"] == "not_validated" for row in shipped["algorithms"])
    assert all(row["power_constrained_feasibility_claimed"] is False for row in shipped["algorithms"])
    assert all(row.get("metric_kind") != "sampled_training_episode" for row in shipped["algorithms"])
    assert all(row["algorithm"] in ALGORITHMS for row in shipped["algorithms"])
    rejected_version = client.post("/api/scheduling/train", json={"scenario_id": "configured", "configuration_version": "v3"})
    assert rejected_version.status_code == 422
    assert "V1 was not used" in rejected_version.json()["detail"]
    assert client.get("/api/scheduling/train/status").json()["state"] == "idle"
    assert tmp_path is not None


def test_automatic_seed_list_and_solver_budgets_do_not_change_themselves():
    from app.techniques.scheduling.experiment_settings import (
        AUTOMATIC_SEEDS,
        automatic_solver_budget,
        optimality_proven,
        resolve_seeds,
        resolve_time_limit,
    )

    mode, seeds = resolve_seeds("automatic", [1, 2], [9])
    assert mode == "automatic"
    assert seeds == [7, 11, 19, 42, 123]
    seeds.append(99)
    assert resolve_seeds("automatic", None, [9])[1] == list(AUTOMATIC_SEEDS)
    assert resolve_seeds("manual", [19, 7], [1]) == ("manual", [19, 7])
    with pytest.raises(SchedulingError):
        resolve_seeds("manual", [], [7])
    with pytest.raises(SchedulingError):
        resolve_seeds("manual", [7, 7], [7])
    assert [automatic_solver_budget(count)[0] for count in (0, 100, 101, 500, 501, 1200, 1201)] == [2, 2, 5, 5, 10, 10, 15]
    manual = resolve_time_limit("manual", 1200, 3.5)
    assert manual["time_limit_s"] == 3.5
    assert manual["automatic_time_limit_s"] == 10.0
    assert manual["optimal_setting_claimed"] is False
    assert resolve_time_limit("automatic", 50, 99)["time_limit_s"] == 2.0
    assert optimality_proven("UNKNOWN", "local_window") is False
    assert optimality_proven("OPTIMAL", "local_window") is False
    assert optimality_proven("FEASIBLE", "global") is False
    assert optimality_proven("INFEASIBLE", "infeasible") is False
    assert optimality_proven("OPTIMAL", "global") is True


def test_each_training_seed_is_recorded_exactly(tmp_path):
    inventory = Inventory(
        _frame(
            [
                _row("M1", 10, 2, "C0", "Z0", 0, 0),
                _row("M2", 8, 2, "C1", "Z0", 1, 0),
                _row("M3", 6, 2, "C2", "Z1", 0, 1),
                _row("M4", 4, 2, "C3", "Z1", 1, 1),
            ]
        )
    )
    rules = _rules(cap=5, controller=True)
    config = PPOConfig(seeds=[11, 7], updates=1, episodes_per_update=1, ppo_epochs=1, knn_k=2)
    first = tmp_path / "a"
    second = tmp_path / "b"
    train_policies(inventory, rules, config, first)
    train_policies(inventory, rules, config, second)
    history = json.loads((first / "ppo_configured_history.json").read_text(encoding="utf-8"))
    assert history["seeds"] == [11, 7]
    assert history["seed_changed_during_run"] is False
    assert history["convergence_guaranteed"] is False
    assert [row["seed"] for row in history["history"]] == [11, 7]
    for seed in (11, 7):
        payload = json.loads((first / f"ppo_configured_seed{seed}_experiment.json").read_text(encoding="utf-8"))
        assert payload["seed"] == seed
        assert payload["history"][0]["seed"] == seed
        assert payload["seed_changed_during_run"] is False
        first_schedule, _, _ = generate_ppo_schedule(inventory, rules, first / f"ppo_configured_seed{seed}.pt", greedy=True)
        second_schedule, _, _ = generate_ppo_schedule(inventory, rules, second / f"ppo_configured_seed{seed}.pt", greedy=True)
        assert first_schedule == second_schedule


def test_engine_records_automatic_and_manual_solver_time(tmp_path):
    from app.techniques.scheduling.engine import ScheduleEngine

    frame = _frame(
        [
            _row("M1", 10, 1, "C0", "Z0"),
            _row("M2", 1, 1, "C1", "Z1"),
            _row("M3", 10, 1, "C2", "Z0"),
            _row("M4", 1, 1, "C3", "Z1"),
        ]
    )

    class Repo:
        def get(self):
            return DatasetBundle(
                memories=frame,
                dies=pd.DataFrame({"t_march_ms": [1.0], "t_total_baseline_ms": [2.0]}),
                events=pd.DataFrame(),
            )

    engine = ScheduleEngine(
        Settings(reports_dir=tmp_path, constraints_path=tmp_path / "missing.json"),
        repository=Repo(),
    )
    automatic = engine.refine("shipped_default", "memory_id_first_fit", None, None, "automatic")
    assert automatic.experiment.time_limit_s == 2.0
    assert automatic.experiment.time_limit_mode == "automatic"
    assert automatic.experiment.memory_count == 4
    assert automatic.experiment.optimal_setting_claimed is False
    assert automatic.solver_status in {"OPTIMAL", "FEASIBLE", "INFEASIBLE", "UNKNOWN"}
    assert automatic.experiment.solver_status == automatic.solver_status
    assert automatic.experiment.optimality_proven is (automatic.solver_status == "OPTIMAL" and automatic.optimality == "global")
    manual = engine.refine("shipped_default", "memory_id_first_fit", 3.25, None, "manual")
    assert manual.experiment.time_limit_s == 3.25
    assert manual.experiment.time_limit_mode == "manual"
    payloads = [json.loads(path.read_text(encoding="utf-8")) for path in (tmp_path / "technique1" / "experiments").glob("cpsat_*.json")]
    assert {item["time_limit_s"] for item in payloads} == {2.0, 3.25}
    assert all(item["optimal_setting_claimed"] is False for item in payloads)
    engine._training.state = "running"
    with pytest.raises(SchedulingError):
        engine.start_training("shipped_default", None, None, None, "automatic")


def test_experiment_defaults_api_uses_inventory_size_and_leaves_the_constraint_file():
    client = TestClient(app)
    before = settings.constraints_path.read_text(encoding="utf-8")
    payload = client.get("/api/scheduling/experiment-defaults").json()
    assert payload["automatic_seeds"] == [7, 11, 19, 42, 123]
    assert payload["seed_count"] == 5
    assert payload["memory_count"] == 1200
    assert payload["automatic_time_limit_s"] == 10
    assert payload["convergence_guaranteed"] is False
    assert payload["generalization_guaranteed"] is False
    assert payload["optimal_setting_claimed"] is False
    rejected = client.post("/api/scheduling/train", json={"scenario_id": "configured", "seed_mode": "manual", "seeds": []})
    assert rejected.status_code == 422
    assert client.get("/api/scheduling/train/status").json()["state"] == "idle"
    assert settings.constraints_path.read_text(encoding="utf-8") == before
