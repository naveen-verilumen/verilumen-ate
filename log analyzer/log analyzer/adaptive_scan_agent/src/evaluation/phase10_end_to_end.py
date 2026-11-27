"""Phase 10 workflow validation.

Catalog and review-API checks use the live Random Forest agent and its frozen
ranking. Synthetic checks keep AdaptiveHistory on AdaptivePatternAgent, so the
offline Naive Bayes experiment still re-ranks after a revealed result.

This module does not fit a new model and does not rerun the 54-die Phase 7
evaluation. It is a workflow check, not a replacement for that benchmark.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from api.app import create_app
from api.dashboard import CatalogBackend
from ml.phase3_data import Catalog, load_catalog, project_root
from recommendation.frequency_policy import (
    POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES,
    POLICY_RANDOM_FOREST_NAIVE_BAYES,
    clip_frequency_prior,
    frequency_sort_order,
    structured_failure_count_and_rate,
)
from recommendation.phase4_engine import rank_patterns
from recommendation.phase4_relationships import HistoryRelationship
from recommendation.recommender import AdaptiveHistory, AdaptivePatternAgent
from recommendation.rf_live import RandomForestLiveAgent, RandomForestLiveHistory

PRIMARY_LOT = "LOT_1"
PRIMARY_DIE = "DIE_04"
PREFIX_STEPS = 20
VALIDATION_LABEL = "Phase 10 workflow validation"

STATE_KEYS = frozenset(
    {
        "lot_id",
        "die_id",
        "executed_patterns",
        "unexecuted_patterns",
        "observed_results",
        "observed_failure_patterns",
        "observed_pass_patterns",
        "number_executed",
        "number_observed_failures",
        "number_observed_passes",
        "observed_compare_failure_rate",
        "observed_failing_vector_ids",
        "candidate_patterns",
        "number_remaining",
    }
)
FORBIDDEN_RESPONSE_KEYS = frozenset(
    {
        "structured_pattern_failure",
        "ground_truth",
        "failed_patterns",
        "die_label",
        "future_results",
        "future_compare",
    }
)


def observation_from_structured_label(structured_label: int) -> str:
    """Map a hidden structured label to the only observation the agent may receive."""
    value = int(structured_label)
    if value == 1:
        return "FAIL"
    if value == 0:
        return "PASS"
    raise ValueError("structured label must be 0 or 1")


def run_phase10(root: Path | None = None) -> dict[str, object]:
    """Run the small validation set and return a JSON-ready result."""
    catalog = load_catalog(root)
    backend = CatalogBackend()
    primary = _locate(catalog, PRIMARY_LOT, PRIMARY_DIE)
    secondary = _other_lot(catalog, PRIMARY_LOT)
    hidden_primary = np.array(catalog.label[primary], copy=True)

    frequency_history, _compare = backend.history_for_die(PRIMARY_LOT, PRIMARY_DIE, "frequency_adaptive")
    machine_history, _compare = backend.history_for_die(PRIMARY_LOT, PRIMARY_DIE, "ml_adaptive")
    client = _client(backend)

    checks = {
        "frequency_no_observations": _frequency_initial(frequency_history, client),
        "ml_no_observations": _ml_initial(machine_history, client),
        "pass_adaptation": _pass_adaptation(),
        "fail_adaptation": _fail_adaptation(client),
        "multiple_observations": _multiple_observations(),
        "reset": _reset(client),
        "policy_isolation": _policy_isolation(client),
        "session_isolation": _session_isolation(client, secondary),
        "leakage": _leakage(machine_history, hidden_primary, client),
        "api": _api_contract(client),
        "dashboard_contract": _dashboard_contract(client),
        "agent_state": _agent_state_check(),
        "determinism": _determinism(frequency_history, machine_history, hidden_primary),
    }
    metrics = {
        "synthetic_complete": _synthetic_metrics(),
        "catalog_frequency_prefix": _catalog_metrics(frequency_history, hidden_primary, "frequency_adaptive"),
        "catalog_ml_prefix": _catalog_metrics(machine_history, hidden_primary, "ml_adaptive"),
    }
    passed = all(bool(item["passed"]) for item in checks.values())
    return {
        "evaluation": VALIDATION_LABEL,
        "replaces_phase7_benchmark": False,
        "hardware_execution": False,
        "production_test_time_claim": False,
        "passed": passed,
        "dies": {
            "primary": {"lot_id": PRIMARY_LOT, "die_id": PRIMARY_DIE, "catalog_index": primary},
            "secondary": {"lot_id": secondary[0], "die_id": secondary[1]},
            "synthetic_patterns": 4,
            "frequency_example_history_dies": 53,
        },
        "checks": checks,
        "metrics": metrics,
        "leakage_test_result": checks["leakage"]["passed"],
        "reset_correctness": checks["reset"]["passed"],
        "session_isolation_result": checks["session_isolation"]["passed"],
        "policy_isolation_result": checks["policy_isolation"]["passed"],
        "deterministic_replay": checks["determinism"]["passed"],
    }


def write_phase10_reports(results: dict[str, object], root: Path | None = None) -> tuple[Path, Path]:
    """Write the Phase 10 report from a completed validation run."""
    base = root or project_root()
    json_path = base / "reports" / "phase10_end_to_end_results.json"
    markdown_path = base / "reports" / "phase10_end_to_end_report.md"
    json_path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(_markdown(results), encoding="utf-8")
    return markdown_path, json_path


def _frequency_initial(history: AdaptiveHistory, client: TestClient) -> dict[str, object]:
    agent = _start_agent(history, PRIMARY_DIE, PRIMARY_LOT)
    ranked = _ranked_ids(agent)
    expected = rank_patterns(
        np.asarray(history.prior),
        list(range(1, int(history.prior.shape[0]) + 1)),
    )
    if ranked != expected:
        raise AssertionError("frequency agent order differs from its frozen prior")
    if agent.recommend_next().observations != 0 or not _untouched_source(agent.recommend_next().source):
        raise AssertionError("frequency session applied an observation before any result")
    counts = np.asarray(history.structured_failure_count)
    rates = np.asarray(history.structured_failure_rate)
    high, low = _count_pair(counts, 15, 11)
    example = _fifteen_versus_ten()
    started = client.post(
        "/api/session/start",
        json={"lot_id": PRIMARY_LOT, "die_id": PRIMARY_DIE, "policy": "frequency_adaptive"},
    )
    if started.status_code != 200:
        raise AssertionError(started.text)
    body = started.json()
    if body["recommendation"]["pattern_id"] != expected[0]:
        raise AssertionError("API frequency recommendation differs from the frequency order")
    if body["explanation"]["observations_applied"] is not False:
        raise AssertionError("frequency start reported an observation")
    if int(history.history_size) != 53:
        raise AssertionError("DIE_04 frequency history is not 53 dies")
    slot = expected[0] - 1
    if int(counts[slot]) != body["explanation"]["historical_structured_failure_count"]:
        raise AssertionError("API count does not match the history count")
    if abs(float(rates[slot]) - float(counts[slot]) / 53.0) > 1e-12:
        raise AssertionError("frequency rate is not count divided by history dies")
    if ranked.index(high + 1) >= ranked.index(low + 1):
        raise AssertionError("a higher historical count did not receive a higher initial rank")
    return {
        "passed": True,
        "policy": "frequency_adaptive",
        "observations": 0,
        "history_die_count": 53,
        "agent_first_pattern_id": ranked[0],
        "frequency_order_first_pattern_id": expected[0],
        "first_count": int(counts[slot]),
        "first_rate": float(rates[slot]),
        "catalog_higher_pattern_id": high + 1,
        "catalog_higher_count": int(counts[high]),
        "catalog_lower_pattern_id": low + 1,
        "catalog_lower_count": int(counts[low]),
        "catalog_higher_rank": ranked.index(high + 1) + 1,
        "catalog_lower_rank": ranked.index(low + 1) + 1,
        "example_15_pattern_id": example["pattern_15"],
        "example_10_pattern_id": example["pattern_10"],
        "example_15_count": 15,
        "example_10_count": 10,
        "example_15_rank": example["rank_15"],
        "example_10_rank": example["rank_10"],
        "example_history_dies": 53,
    }


def _ml_initial(history: AdaptiveHistory | RandomForestLiveHistory, client: TestClient) -> dict[str, object]:
    recorded_policy = getattr(history, "policy", None)
    if recorded_policy is not None and recorded_policy != POLICY_RANDOM_FOREST_NAIVE_BAYES:
        raise AssertionError("ml history was not built by the forest policy")
    agent = _start_agent(history, PRIMARY_DIE, PRIMARY_LOT)
    first = agent.recommend_next()
    expected = rank_patterns(np.asarray(history.prior), list(range(1, history.prior.shape[0] + 1)))[0]
    if first.pattern_id != expected or first.observations != 0 or not _untouched_source(first.source):
        raise AssertionError("ML recommendation is not the untouched forest prior")
    rates = np.asarray(history.structured_failure_rate, dtype=np.float64)
    if np.allclose(history.prior, rates):
        raise AssertionError("forest prior is identical to the historical failure rate")
    prior = float(history.prior[first.pattern_id - 1])
    rate = float(rates[first.pattern_id - 1])
    if abs(prior - rate) <= 1e-4:
        raise AssertionError("recommended model prior is not distinct from its historical rate")
    frequency_order = frequency_sort_order(history.structured_failure_count, rates)
    machine_order = rank_patterns(np.asarray(history.prior), list(range(1, history.prior.shape[0] + 1)))
    if machine_order == frequency_order:
        raise AssertionError("ML ranking imposed frequency order")
    inversion = _inversion(frequency_order, machine_order, rates)
    omitted = client.post("/api/session/start", json={"lot_id": PRIMARY_LOT, "die_id": PRIMARY_DIE})
    explicit = client.post(
        "/api/session/start",
        json={"lot_id": PRIMARY_LOT, "die_id": PRIMARY_DIE, "policy": "ml_adaptive"},
    )
    if omitted.status_code != 200 or explicit.status_code != 200:
        raise AssertionError("ML session start failed")
    left, right = omitted.json(), explicit.json()
    if left["policy"] != "ml_adaptive" or right["policy"] != "ml_adaptive":
        raise AssertionError("omitted policy did not select ml_adaptive")
    if left["recommendation"]["pattern_id"] != first.pattern_id or right["recommendation"]["pattern_id"] != first.pattern_id:
        raise AssertionError("API ML recommendation differs from the agent prior")
    labels = [field["label"] for field in left["explanation"]["fields"]]
    if labels[0] != "Model Prior" or "Historical failure rate" in labels:
        raise AssertionError("model prior was labeled as a historical failure rate")
    return {
        "passed": True,
        "policy": "ml_adaptive",
        "observations": 0,
        "first_pattern_id": first.pattern_id,
        "model_prior": prior,
        "historical_rate": rate,
        "frequency_monotonicity_imposed": False,
        "inversion_higher_rate_pattern_id": inversion[0],
        "inversion_lower_rate_pattern_id": inversion[1],
        "omitted_policy": left["policy"],
    }


def _pass_adaptation() -> dict[str, object]:
    agent, history, hidden = _synthetic_agent()
    first = agent.recommend_next()
    hidden_before = np.array(hidden, copy=True)
    removal = rank_patterns(history.prior, [pattern_id for pattern_id in range(1, 5) if pattern_id != first.pattern_id])
    agent.observe(first.pattern_id, "PASS")
    adaptive = _ranked_ids(agent)
    hidden[adaptive[0] - 1] = 1 - int(hidden[adaptive[0] - 1])
    after_flip = _ranked_ids(agent)
    if first.pattern_id in adaptive or adaptive == removal or after_flip != adaptive:
        raise AssertionError("PASS adaptation did not change rank beyond removal, or a hidden flip leaked")
    if set(agent.state.observed_results) != {first.pattern_id}:
        raise AssertionError("PASS stored a result for a pattern that was not observed")
    if not np.array_equal(hidden_before, _synthetic_hidden()):
        raise AssertionError("the original hidden labels were not kept separate from the agent")
    return {
        "passed": True,
        "policy": "frequency_adaptive",
        "observed_pattern_id": first.pattern_id,
        "observation": "PASS",
        "ranking_changed_beyond_removal": True,
        "hidden_flip_changed_recommendation": False,
        "remaining_order": adaptive,
        "static_removal_order": removal,
    }


def _fail_adaptation(client: TestClient) -> dict[str, object]:
    agent, history, _hidden = _synthetic_agent()
    first = agent.recommend_next()
    agent.observe(first.pattern_id, "FAIL")
    recommendation = agent.recommend_next(top_n=agent.state.number_remaining)
    if first.pattern_id in _ranked_ids(agent):
        raise AssertionError("FAIL left the observed pattern eligible")
    if recommendation.source != "naive_bayes_update" or agent.policy != POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES:
        raise AssertionError("FAIL did not keep the frequency policy and adaptive update")
    moved = any(
        abs(float(score) - float(history.prior[pattern_id - 1])) > 1e-12
        for pattern_id, score, _rank in recommendation.top_patterns
    )
    if not moved:
        raise AssertionError("FAIL observation left every adaptive score equal to the prior")
    if len(agent.state.observed_results) != 1:
        raise AssertionError("FAIL stored more than the one revealed result")
    started = client.post(
        "/api/session/start",
        json={"lot_id": PRIMARY_LOT, "die_id": PRIMARY_DIE, "policy": "frequency_adaptive"},
    ).json()
    failed = client.post(
        "/api/session/observe",
        json={
            "session_id": started["session_id"],
            "pattern_id": started["recommendation"]["pattern_id"],
            "result": "FAIL",
        },
    ).json()
    if failed["policy"] != "frequency_adaptive" or failed["executed_count"] != 1:
        raise AssertionError("API FAIL changed the selected policy")
    if started["recommendation"]["pattern_id"] not in failed["executed_patterns"]:
        raise AssertionError("API FAIL did not record the observed pattern")
    if failed["recommendation"]["pattern_id"] in failed["executed_patterns"]:
        raise AssertionError("API recommended an executed pattern after FAIL")
    return {
        "passed": True,
        "policy": "frequency_adaptive",
        "observed_pattern_id": first.pattern_id,
        "observation": "FAIL",
        "adaptive_evidence_incorporated": True,
        "api_policy_after_fail": failed["policy"],
        "future_results_in_state": False,
    }


def _multiple_observations() -> dict[str, object]:
    agent, _history, hidden = _synthetic_agent()
    seen: list[int] = []
    observations: list[str] = []
    for _step in range(3):
        chosen = agent.recommend_next()
        if chosen.pattern_id in seen:
            raise AssertionError("recommendation repeated an observed pattern")
        observation = observation_from_structured_label(int(hidden[chosen.pattern_id - 1]))
        agent.observe(chosen.pattern_id, observation)
        seen.append(chosen.pattern_id)
        observations.append(observation)
        _assert_state(agent, seen)
    return {
        "passed": True,
        "recommendations": seen,
        "observations": observations,
        "unique_recommendations": len(set(seen)),
        "duplicate_recommendations": 0,
    }


def _reset(client: TestClient) -> dict[str, object]:
    frequency = _reset_one(client, "frequency_adaptive")
    machine = _reset_one(client, "ml_adaptive")
    return {"passed": True, "frequency_adaptive": frequency, "ml_adaptive": machine}


def _reset_one(client: TestClient, policy: str) -> dict[str, object]:
    started = client.post(
        "/api/session/start",
        json={"lot_id": PRIMARY_LOT, "die_id": PRIMARY_DIE, "policy": policy},
    ).json()
    session_id = started["session_id"]
    initial = started["recommendation"]["pattern_id"]
    for _step in range(3):
        current = client.get("/api/session/recommendation", params={"session_id": session_id}).json()
        client.post(
            "/api/session/observe",
            json={"session_id": session_id, "pattern_id": current["pattern_id"], "result": "PASS"},
        )
    reset = client.post("/api/session/reset", json={"session_id": session_id}).json()
    if reset["policy"] != policy or reset["executed_patterns"] != [] or reset["executed_count"] != 0:
        raise AssertionError(f"reset did not clear the {policy} session")
    if reset["recommendation"]["pattern_id"] != initial or not _untouched_source(reset["recommendation"]["source"]):
        raise AssertionError(f"reset did not restore the {policy} initial recommendation")
    if reset["explanation"]["observations_applied"] is not False:
        raise AssertionError("reset still reported an observation")
    return {
        "policy": policy,
        "initial_pattern_id": initial,
        "restored_pattern_id": reset["recommendation"]["pattern_id"],
        "executed_patterns": reset["executed_patterns"],
        "observations": 0,
    }


def _policy_isolation(client: TestClient) -> dict[str, object]:
    machine = client.post(
        "/api/session/start",
        json={"lot_id": PRIMARY_LOT, "die_id": PRIMARY_DIE, "policy": "ml_adaptive"},
    ).json()
    frequency = client.post(
        "/api/session/start",
        json={"lot_id": PRIMARY_LOT, "die_id": PRIMARY_DIE, "policy": "frequency_adaptive"},
    ).json()
    machine_before = machine["recommendation"]["pattern_id"]
    frequency_before = frequency["recommendation"]["pattern_id"]
    frequency_score = frequency["recommendation"]["adaptive_score"]
    client.post(
        "/api/session/observe",
        json={"session_id": machine["session_id"], "pattern_id": machine_before, "result": "PASS"},
    )
    frequency_after = client.get("/api/session/state", params={"session_id": frequency["session_id"]}).json()
    if frequency_after["executed_count"] != 0 or frequency_after["recommendation"]["pattern_id"] != frequency_before:
        raise AssertionError("an ML observation changed the frequency session")
    if frequency_after["recommendation"]["adaptive_score"] != frequency_score:
        raise AssertionError("an ML observation changed the frequency score")
    client.post(
        "/api/session/observe",
        json={"session_id": frequency["session_id"], "pattern_id": frequency_before, "result": "FAIL"},
    )
    machine_after = client.get("/api/session/state", params={"session_id": machine["session_id"]}).json()
    if machine_after["executed_count"] != 1 or machine_after["policy"] != "ml_adaptive":
        raise AssertionError("a frequency observation changed the ML session")
    if frequency_after["policy"] != "frequency_adaptive":
        raise AssertionError("frequency session lost its policy")
    return {
        "passed": True,
        "ml_pattern_id": machine_before,
        "frequency_pattern_id": frequency_before,
        "ml_executed_after_frequency_observation": machine_after["executed_count"],
        "frequency_executed_after_ml_observation": frequency_after["executed_count"],
    }


def _session_isolation(client: TestClient, secondary: tuple[str, str]) -> dict[str, object]:
    first = client.post(
        "/api/session/start",
        json={"lot_id": PRIMARY_LOT, "die_id": PRIMARY_DIE, "policy": "frequency_adaptive"},
    ).json()
    second = client.post(
        "/api/session/start",
        json={"lot_id": secondary[0], "die_id": secondary[1], "policy": "frequency_adaptive"},
    ).json()
    second_before = second["recommendation"]["pattern_id"]
    second_score = second["recommendation"]["adaptive_score"]
    client.post(
        "/api/session/observe",
        json={
            "session_id": first["session_id"],
            "pattern_id": first["recommendation"]["pattern_id"],
            "result": "FAIL",
        },
    )
    untouched = client.get("/api/session/state", params={"session_id": second["session_id"]}).json()
    if untouched["executed_count"] != 0 or untouched["recommendation"]["pattern_id"] != second_before:
        raise AssertionError("one die's observation changed the other die")
    if untouched["recommendation"]["adaptive_score"] != second_score or untouched["policy"] != "frequency_adaptive":
        raise AssertionError("the second session did not stay on its own frequency prior")
    client.post(
        "/api/session/observe",
        json={"session_id": second["session_id"], "pattern_id": second_before, "result": "PASS"},
    )
    first_after = client.get("/api/session/state", params={"session_id": first["session_id"]}).json()
    if first_after["executed_count"] != 1:
        raise AssertionError("the second die's observation changed the first die")
    return {
        "passed": True,
        "policy": "frequency_adaptive",
        "first_die": PRIMARY_DIE,
        "second_lot": secondary[0],
        "second_die": secondary[1],
        "second_pattern_id": second_before,
        "first_executed_after_second_observation": first_after["executed_count"],
        "second_executed_before_its_own_observation": untouched["executed_count"],
    }


def _leakage(history: AdaptiveHistory, hidden: np.ndarray, client: TestClient) -> dict[str, object]:
    agent = _start_agent(history, PRIMARY_DIE, PRIMARY_LOT)
    before = agent.recommend_next()
    private = np.array(hidden, copy=True)
    other = next(pattern_id for pattern_id in range(1, private.shape[0] + 1) if pattern_id != before.pattern_id)
    private[other - 1] = 1 - int(private[other - 1])
    after = agent.recommend_next()
    if before.pattern_id != after.pattern_id or before.score != after.score:
        raise AssertionError("flipping an unobserved hidden label changed the recommendation")
    _assert_state(agent, [])
    rejected = client.post(
        "/api/session/start",
        json={"lot_id": PRIMARY_LOT, "die_id": PRIMARY_DIE, "policy": "ml_adaptive", "ground_truth": [1]},
    )
    if rejected.status_code != 400 or "Traceback" in rejected.text:
        raise AssertionError("hidden ground truth was accepted by the API")
    if rejected.json()["detail"] != "The request includes a field the API does not accept.":
        raise AssertionError("hidden-field rejection did not use the public detail")
    started = client.post(
        "/api/session/start",
        json={"lot_id": PRIMARY_LOT, "die_id": PRIMARY_DIE, "policy": "ml_adaptive"},
    ).json()
    keys = _nested_keys(started)
    if keys & FORBIDDEN_RESPONSE_KEYS:
        raise AssertionError(f"session response exposed {sorted(keys & FORBIDDEN_RESPONSE_KEYS)}")
    if started["timeline"] != [] or started["executed_patterns"] != []:
        raise AssertionError("a new session already contained observations")
    return {
        "passed": True,
        "recommendation_before_flip": before.pattern_id,
        "recommendation_after_flip": after.pattern_id,
        "flipped_unobserved_pattern_id": other,
        "hidden_field_status": rejected.status_code,
        "forbidden_keys_in_response": [],
        "evaluator_owns_structured_labels": True,
    }


def _api_contract(client: TestClient) -> dict[str, object]:
    omitted = client.post("/api/session/start", json={"lot_id": PRIMARY_LOT, "die_id": PRIMARY_DIE}).json()
    frequency = client.post(
        "/api/session/start",
        json={"lot_id": PRIMARY_LOT, "die_id": PRIMARY_DIE, "policy": "frequency_adaptive"},
    ).json()
    invalid = client.post(
        "/api/session/start",
        json={"lot_id": PRIMARY_LOT, "die_id": PRIMARY_DIE, "policy": "something_invalid"},
    )
    if omitted["policy"] != "ml_adaptive" or frequency["policy"] != "frequency_adaptive":
        raise AssertionError("start did not report the selected policy")
    if invalid.status_code != 400 or invalid.json()["detail"] != "Policy must be ml_adaptive or frequency_adaptive.":
        raise AssertionError("invalid policy was not rejected")
    if "Traceback" in invalid.text:
        raise AssertionError("invalid policy returned a traceback")
    session_id = frequency["session_id"]
    recommendation = client.get("/api/session/recommendation", params={"session_id": session_id}).json()
    observed = client.post(
        "/api/session/observe",
        json={"session_id": session_id, "pattern_id": recommendation["pattern_id"], "result": "PASS"},
    ).json()
    state = client.get("/api/session/state", params={"session_id": session_id}).json()
    reset = client.post("/api/session/reset", json={"session_id": session_id}).json()
    policies = [
        omitted["policy"],
        frequency["policy"],
        recommendation["policy"],
        observed["policy"],
        state["policy"],
        reset["policy"],
    ]
    if recommendation["policy"] != "frequency_adaptive" or observed["policy"] != "frequency_adaptive":
        raise AssertionError("observation endpoints dropped the frequency policy")
    if state["policy"] != "frequency_adaptive" or reset["policy"] != "frequency_adaptive":
        raise AssertionError("state or reset dropped the frequency policy")
    if omitted["policy_name"] != "ML Adaptive" or frequency["policy_name"] != "Frequency Adaptive":
        raise AssertionError("policy display name was not returned")
    return {
        "passed": True,
        "default_policy": omitted["policy"],
        "policies_reported": policies,
        "invalid_policy_status": invalid.status_code,
        "invalid_policy_detail": invalid.json()["detail"],
    }


def _dashboard_contract(client: TestClient) -> dict[str, object]:
    machine = client.post(
        "/api/session/start",
        json={"lot_id": PRIMARY_LOT, "die_id": PRIMARY_DIE, "policy": "ml_adaptive"},
    ).json()
    frequency = client.post(
        "/api/session/start",
        json={"lot_id": PRIMARY_LOT, "die_id": PRIMARY_DIE, "policy": "frequency_adaptive"},
    ).json()
    machine_fields = _field_map(machine)
    frequency_fields = _field_map(frequency)
    for body, prior_label in ((machine, "Model Prior"), (frequency, "Historical Frequency Prior")):
        fields = _field_map(body)
        required = [
            prior_label,
            "Adaptive Score",
            "Historical Structured-Failure Count",
            "Historical Structured-Failure Rate",
        ]
        if any(label not in fields for label in required):
            raise AssertionError(f"dashboard payload is missing {required}")
        recommendation = body["recommendation"]
        explanation = body["explanation"]
        if recommendation["pattern_id"] != explanation["pattern_id"] or recommendation["rank"] != 1:
            raise AssertionError("recommendation identity was incomplete")
        if "adaptive_score" not in recommendation or explanation["observations_applied"] is not False:
            raise AssertionError("adaptive score or observation flag was missing")
        if explanation["history_die_count"] != 53:
            raise AssertionError("history die count was missing")
        if explanation["historical_structured_failure_count"] is None:
            raise AssertionError("structured-failure count was missing")
        if explanation["historical_structured_failure_rate"] is None:
            raise AssertionError("structured-failure rate was missing")
    if "dies" not in machine_fields["Historical Structured-Failure Rate"]:
        raise AssertionError("historical rate was not shown as a count over dies")
    if "dies" in machine_fields["Model Prior"] or "%" in machine_fields["Model Prior"]:
        raise AssertionError("model prior was displayed as a failure rate")
    if "Historical failure rate" in machine_fields or "Historical failure rate" in frequency_fields:
        raise AssertionError("a field labeled the model score as a historical failure rate")
    return {
        "passed": True,
        "ml_prior_label": "Model Prior",
        "frequency_prior_label": "Historical Frequency Prior",
        "shared_labels": [
            "Adaptive Score",
            "Historical Structured-Failure Count",
            "Historical Structured-Failure Rate",
        ],
        "ml_model_prior_display": machine_fields["Model Prior"],
        "ml_rate_display": machine_fields["Historical Structured-Failure Rate"],
        "frequency_prior_display": frequency_fields["Historical Frequency Prior"],
        "frequency_rate_display": frequency_fields["Historical Structured-Failure Rate"],
    }


def _agent_state_check() -> dict[str, object]:
    steps = _walk_synthetic(4)
    return {
        "passed": True,
        "executed_patterns": steps["executed_patterns"],
        "remaining_patterns": steps["remaining_patterns"],
        "observed_results_match_executed": True,
        "recommendation_chosen_from_remaining": True,
        "duplicate_recommendations": steps["duplicate_recommendations"],
    }


def _determinism(
    frequency_history: AdaptiveHistory,
    machine_history: AdaptiveHistory,
    hidden: np.ndarray,
) -> dict[str, object]:
    synthetic_a = _pattern_sequence(_walk_synthetic(4))
    synthetic_b = _pattern_sequence(_walk_synthetic(4))
    frequency_a = _pattern_sequence(_walk_history(frequency_history, hidden, PREFIX_STEPS, PRIMARY_DIE, PRIMARY_LOT))
    frequency_b = _pattern_sequence(_walk_history(frequency_history, hidden, PREFIX_STEPS, PRIMARY_DIE, PRIMARY_LOT))
    machine_a = _pattern_sequence(_walk_history(machine_history, hidden, PREFIX_STEPS, PRIMARY_DIE, PRIMARY_LOT))
    machine_b = _pattern_sequence(_walk_history(machine_history, hidden, PREFIX_STEPS, PRIMARY_DIE, PRIMARY_LOT))
    if synthetic_a != synthetic_b or frequency_a != frequency_b or machine_a != machine_b:
        raise AssertionError("replaying the same history and observations changed the sequence")
    return {
        "passed": True,
        "synthetic_steps": len(synthetic_a),
        "frequency_steps": len(frequency_a),
        "ml_steps": len(machine_a),
        "sequences_identical": True,
    }


def _synthetic_metrics() -> dict[str, object]:
    walked = _walk_synthetic(4)
    return _metrics(walked, "frequency_adaptive", "synthetic_complete")


def _catalog_metrics(history: AdaptiveHistory, hidden: np.ndarray, policy: str) -> dict[str, object]:
    walked = _walk_history(history, hidden, PREFIX_STEPS, PRIMARY_DIE, PRIMARY_LOT)
    return _metrics(walked, policy, "catalog_prefix")


def _metrics(walked: dict[str, object], policy: str, scenario: str) -> dict[str, object]:
    steps = list(walked["steps"])
    discovered = [step for step in steps if step["structured_failure"] == 1]
    payload: dict[str, object] = {
        "label": VALIDATION_LABEL,
        "scenario": scenario,
        "policy": policy,
        "total_recommendations": len(steps),
        "unique_recommendations": len({step["pattern_id"] for step in steps}),
        "duplicate_recommendations": walked["duplicate_recommendations"],
        "observed_patterns": len(steps),
        "remaining_patterns": walked["remaining_patterns"],
        "structured_failures_discovered": len(discovered),
        "first_structured_failure_step": None if not discovered else discovered[0]["step"],
    }
    for checkpoint in (5, 10, 20):
        if len(steps) >= checkpoint:
            payload[f"cumulative_structured_failures_at_{checkpoint}"] = sum(
                int(step["structured_failure"]) for step in steps[:checkpoint]
            )
    return payload


def _walk_synthetic(steps: int) -> dict[str, object]:
    agent, _history, hidden = _synthetic_agent()
    return _walk(agent, hidden, steps)


def _walk_history(
    history: AdaptiveHistory,
    hidden: np.ndarray,
    steps: int,
    die_id: str,
    lot_id: str,
) -> dict[str, object]:
    return _walk(_start_agent(history, die_id, lot_id), hidden, steps)


def _walk(agent: AdaptivePatternAgent, hidden: np.ndarray, steps: int) -> dict[str, object]:
    seen: list[int] = []
    recorded: list[dict[str, object]] = []
    private = np.array(hidden, copy=True)
    for step in range(1, steps + 1):
        chosen = agent.recommend_next()
        if chosen.pattern_id in seen:
            raise AssertionError("the agent recommended a pattern that was already observed")
        if chosen.pattern_id not in agent.state.unexecuted_patterns:
            raise AssertionError("the recommendation was not chosen from the remaining patterns")
        label = int(private[chosen.pattern_id - 1])
        observation = observation_from_structured_label(label)
        agent.observe(chosen.pattern_id, observation)
        seen.append(chosen.pattern_id)
        _assert_state(agent, seen)
        recorded.append(
            {
                "step": step,
                "pattern_id": chosen.pattern_id,
                "observation": observation,
                "structured_failure": label,
                "source": chosen.source,
            }
        )
    if steps == int(agent.history.prior.shape[0]):
        try:
            agent.recommend_next()
        except ValueError as exc:
            if "no unexecuted" not in str(exc):
                raise
        else:
            raise AssertionError("a finished die still returned a recommendation")
    return {
        "steps": recorded,
        "executed_patterns": list(agent.state.executed_patterns),
        "remaining_patterns": agent.state.number_remaining,
        "duplicate_recommendations": len(seen) - len(set(seen)),
    }


def _fifteen_versus_ten() -> dict[str, int]:
    labels = np.zeros((53, 2), dtype=np.float64)
    labels[:15, 0] = 1
    labels[:10, 1] = 1
    count, rate = structured_failure_count_and_rate(labels)
    history = AdaptiveHistory(
        prior=clip_frequency_prior(rate),
        relationship=HistoryRelationship.from_history(
            labels,
            np.zeros_like(labels, dtype=np.uint8),
            np.zeros(labels.shape, dtype=np.uint32),
        ),
        policy=POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES,
        structured_failure_count=count,
        structured_failure_rate=rate,
        history_size=53,
    )
    agent = _start_agent(history, "DIE_EXAMPLE", "LOT_EXAMPLE")
    order = _ranked_ids(agent)
    expected = frequency_sort_order(count, rate)
    if order != expected or order != [1, 2]:
        raise AssertionError("15/53 did not outrank 10/53")
    if int(count[0]) != 15 or int(count[1]) != 10:
        raise AssertionError("the frequency example did not contain counts 15 and 10")
    return {"pattern_15": 1, "pattern_10": 2, "rank_15": 1, "rank_10": 2}


def _synthetic_agent() -> tuple[AdaptivePatternAgent, AdaptiveHistory, np.ndarray]:
    labels = np.zeros((12, 4), dtype=np.float64)
    labels[:6, 0] = 1
    labels[:4, 1] = 1
    labels[4:6, 2] = 1
    labels[5, 3] = 1
    compare = np.zeros((12, 4), dtype=np.uint8)
    compare[[0, 1, 2, 3, 6, 7, 8, 9, 10, 11], 0] = 1
    count, rate = structured_failure_count_and_rate(labels)
    history = AdaptiveHistory(
        prior=clip_frequency_prior(rate),
        relationship=HistoryRelationship.from_history(labels, compare, np.zeros(labels.shape, dtype=np.uint32)),
        policy=POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES,
        structured_failure_count=count,
        structured_failure_rate=rate,
        history_size=12,
    )
    return _start_agent(history, "DIE_SYN", "LOT_SYN"), history, _synthetic_hidden()


def _synthetic_hidden() -> np.ndarray:
    return np.array([1, 0, 1, 0], dtype=np.int8)


def _untouched_source(source: str) -> bool:
    """Offline Naive Bayes reports static_prior. The live forest reports random_forest."""
    return source in {"static_prior", "random_forest"}


def _start_agent(history: AdaptiveHistory | RandomForestLiveHistory, die_id: str, lot_id: str):
    """Keep each history on the agent that owns that contract.

    RandomForestLiveHistory is the frozen production prior. AdaptiveHistory is
    the offline Naive Bayes prior. Neither agent accepts the other type.
    """
    if isinstance(history, RandomForestLiveHistory):
        agent = RandomForestLiveAgent(history)
    elif isinstance(history, AdaptiveHistory):
        agent = AdaptivePatternAgent(history)
    else:
        raise TypeError("history must be an AdaptiveHistory or a RandomForestLiveHistory")
    agent.start_new_die(die_id, lot_id)
    return agent


def _ranked_ids(agent: AdaptivePatternAgent) -> list[int]:
    state = agent.state
    if state is None:
        raise AssertionError("start_new_die was not called")
    recommendation = agent.recommend_next(top_n=state.number_remaining)
    return [pattern_id for pattern_id, _score, _rank in recommendation.top_patterns]


def _assert_state(agent: AdaptivePatternAgent, observed: list[int]) -> None:
    state = agent.state
    if state is None:
        raise AssertionError("agent state is missing")
    if set(state.executed_patterns) != set(observed) or len(state.executed_patterns) != len(observed):
        raise AssertionError("executed patterns are not exactly the observed patterns")
    if set(state.observed_results) != set(observed):
        raise AssertionError("state holds a result for a pattern that was not observed")
    if any(pattern_id in state.observed_results for pattern_id in state.unexecuted_patterns):
        raise AssertionError("an unexecuted pattern has a result")
    if any(result not in {"PASS", "FAIL"} for result in state.observed_results.values()):
        raise AssertionError("state stored something other than PASS or FAIL")
    payload = state.public_dict()
    if set(payload) != STATE_KEYS:
        raise AssertionError(f"agent state keys changed: {sorted(set(payload) ^ STATE_KEYS)}")
    if state.number_remaining:
        chosen = agent.recommend_next().pattern_id
        if chosen not in state.unexecuted_patterns or chosen in state.executed_patterns:
            raise AssertionError("the next recommendation is not among the remaining patterns")


def _count_pair(count: np.ndarray, higher: int, lower: int) -> tuple[int, int]:
    high = next(index for index, value in enumerate(count) if int(value) == higher)
    low = next(index for index, value in enumerate(count) if int(value) == lower)
    return high, low


def _inversion(frequency_order: list[int], machine_order: list[int], rates: np.ndarray) -> tuple[int, int]:
    frequency_rank = {pattern_id: rank for rank, pattern_id in enumerate(frequency_order)}
    machine_rank = {pattern_id: rank for rank, pattern_id in enumerate(machine_order)}
    for pattern_id in range(1, rates.shape[0] + 1):
        for other in range(pattern_id + 1, rates.shape[0] + 1):
            higher, lower = (pattern_id, other) if rates[pattern_id - 1] > rates[other - 1] else (other, pattern_id)
            if rates[higher - 1] == rates[lower - 1]:
                continue
            if machine_rank[higher] > machine_rank[lower] and frequency_rank[higher] < frequency_rank[lower]:
                return higher, lower
    raise AssertionError("expected the forest prior to disagree with frequency order somewhere")


def _pattern_sequence(walked: dict[str, object]) -> list[tuple[int, str]]:
    return [(int(step["pattern_id"]), str(step["observation"])) for step in walked["steps"]]


def _field_map(body: dict[str, object]) -> dict[str, str]:
    explanation = body["explanation"]
    return {str(field["label"]): str(field["value"]) for field in explanation["fields"]}


def _nested_keys(value: object) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        found.update(str(key) for key in value)
        for item in value.values():
            found.update(_nested_keys(item))
    elif isinstance(value, list):
        for item in value:
            found.update(_nested_keys(item))
    return found


def _client(backend: CatalogBackend) -> TestClient:
    app = create_app(
        history_for_die=backend.history_for_die,
        catalog_lots=backend.lots(),
        pattern_count=backend.pattern_count(),
        evaluation_curve={"label": "Evaluation / Simulation", "note": "Phase 10 fixture", "series": []},
    )
    return TestClient(app)


def _locate(catalog: Catalog, lot_id: str, die_id: str) -> int:
    for index, (lot, die) in enumerate(zip(catalog.lot_key, catalog.die_key)):
        if lot == lot_id and die == die_id:
            return index
    raise LookupError(f"{lot_id} / {die_id} is not in the catalog")


def _other_lot(catalog: Catalog, lot_id: str) -> tuple[str, str]:
    for lot, die in zip(catalog.lot_key, catalog.die_key):
        if lot != lot_id:
            return lot, die
    raise LookupError("a second lot is required for session isolation")


def _markdown(results: dict[str, object]) -> str:
    checks = results["checks"]
    metrics = results["metrics"]
    dies = results["dies"]
    lines = [
        "# Phase 10 end-to-end validation",
        "",
        "Phase 10 validates workflow correctness and agent-state behavior. It is not a replacement for the Phase 7 54-die performance evaluation.",
        "",
        "On this synthetic dataset, the figures below describe a small workflow validation. They are not a measured reduction in production semiconductor test time, and they do not come from hardware execution.",
        "",
        f"Overall result: {'pass' if results['passed'] else 'fail'}.",
        "",
        "## Scenarios",
        "",
        f"- Primary catalog die: {dies['primary']['lot_id']} / {dies['primary']['die_id']}.",
        f"- Second catalog die: {dies['secondary']['lot_id']} / {dies['secondary']['die_id']}.",
        "- Synthetic 4-pattern die for PASS, FAIL, repeated recommendations, and a finished execution.",
        "- In-memory 53-die frequency example with structured-failure counts 15 and 10.",
        "",
        "Policies tested: `ml_adaptive` and `frequency_adaptive`.",
        "",
        "## Checks",
        "",
        "| check | result |",
        "|---|---|",
    ]
    for name, payload in checks.items():
        lines.append(f"| {name} | {'pass' if payload['passed'] else 'fail'} |")
    lines.extend(
        [
            "",
            "## Workflow metrics",
            "",
            "These counts are labeled Phase 10 workflow validation. They are not a new 54-die benchmark.",
            "",
        ]
    )
    for name, payload in metrics.items():
        lines.append(f"### {name}")
        lines.append("")
        lines.append(f"- Policy: `{payload['policy']}`.")
        lines.append(f"- Recommendations: {payload['total_recommendations']}.")
        lines.append(f"- Unique recommendations: {payload['unique_recommendations']}.")
        lines.append(f"- Duplicate recommendations: {payload['duplicate_recommendations']}.")
        lines.append(f"- Observed patterns: {payload['observed_patterns']}.")
        lines.append(f"- Remaining patterns: {payload['remaining_patterns']}.")
        lines.append(f"- Structured failures discovered: {payload['structured_failures_discovered']}.")
        lines.append(f"- First structured-failure step: {payload['first_structured_failure_step']}.")
        for checkpoint in (5, 10, 20):
            key = f"cumulative_structured_failures_at_{checkpoint}"
            if key in payload:
                lines.append(f"- Cumulative structured failures after {checkpoint} recommendations: {payload[key]}.")
        lines.append("")
    frequency = checks["frequency_no_observations"]
    machine = checks["ml_no_observations"]
    lines.extend(
        [
            "## Policy results",
            "",
            (
                f"Frequency Adaptive first recommends P{frequency['agent_first_pattern_id']} "
                f"with historical count {frequency['first_count']} / {frequency['history_die_count']}."
            ),
            (
                f"On {PRIMARY_LOT}/{PRIMARY_DIE}, count {frequency['catalog_higher_count']} "
                f"(P{frequency['catalog_higher_pattern_id']}) ranks "
                f"{frequency['catalog_higher_rank']}, ahead of count {frequency['catalog_lower_count']} "
                f"(P{frequency['catalog_lower_pattern_id']}, rank {frequency['catalog_lower_rank']})."
            ),
            "The in-memory example ranks the 15/53 pattern ahead of the 10/53 pattern.",
            (
                f"ML Adaptive first recommends P{machine['first_pattern_id']}. "
                f"Its model prior is {machine['model_prior']:.6f} and its historical rate is "
                f"{machine['historical_rate']:.6f}. Frequency monotonicity is not imposed."
            ),
            "",
            "## Leakage, reset, isolation, and replay",
            "",
            f"- Leakage check: {'pass' if results['leakage_test_result'] else 'fail'}.",
            f"- Reset check: {'pass' if results['reset_correctness'] else 'fail'}.",
            f"- Session isolation: {'pass' if results['session_isolation_result'] else 'fail'}.",
            f"- Policy isolation: {'pass' if results['policy_isolation_result'] else 'fail'}.",
            f"- Deterministic replay: {'pass' if results['deterministic_replay'] else 'fail'}.",
            f"- API check: {'pass' if checks['api']['passed'] else 'fail'}.",
            f"- Dashboard contract: {'pass' if checks['dashboard_contract']['passed'] else 'fail'}.",
            "",
        ]
    )
    return "\n".join(lines)
