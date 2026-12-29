"""PPO V2 evaluation helpers. Importing this module does not train or write a checkpoint."""

from __future__ import annotations

import time

import numpy as np

from app.techniques.scheduling.baselines import pack
from app.techniques.scheduling.inventory import Inventory
from app.techniques.scheduling.metrics import evaluate_schedule, violation_count
from app.techniques.scheduling.ppo import _decode
from app.techniques.scheduling.scenarios import ActiveRules

EVALUATION_METHODS = (
    "greedy",
    "sampled",
    "best_of_10",
    "best_of_50",
    "best_of_100",
    "first_fit_decreasing",
    "longest_processing_time",
)
BEST_OF = {"best_of_10": 10, "best_of_50": 50, "best_of_100": 100}


def proposed_phi(closed_makespan_us: float, open_session_max_us: float, serial_us: float) -> float:
    """Potential from the Phase 4 proposal. Not used as a training reward."""
    if serial_us == 0:
        raise ValueError("Serial duration is zero. The potential was not evaluated.")
    return -(closed_makespan_us + open_session_max_us) / serial_us


def shaping_remainder(gamma: float, episode_length: int, terminal_potential: float, initial_potential: float = 0.0) -> float:
    """gamma^T Phi(s_T) - Phi(s_0). This is the amount added to the discounted return."""
    return (gamma ** episode_length) * terminal_potential - initial_potential


def evaluate_inference_methods(
    policy,
    inventory: Inventory,
    rules: ActiveRules,
    tensors,
    *,
    policy_seed: int,
    rollout_count: int,
    rollout_seed_start: int,
    methods: list[str] | None = None,
) -> dict:
    """Compare decode methods on a frozen policy. Does not read or write training episodes."""
    selected = list(EVALUATION_METHODS if methods is None else methods)
    unknown = sorted(set(selected) - set(EVALUATION_METHODS))
    if unknown:
        raise ValueError(f"Unknown evaluation method: {', '.join(unknown)}. No schedule was generated.")
    if rollout_count < 0:
        raise ValueError("Evaluation rollout count cannot be negative.")
    rollout_seeds = [int(rollout_seed_start) + index for index in range(rollout_count)]
    report = {
        "metric_kind": "inference_evaluation",
        "training_episodes_included": False,
        "policy_seed": policy_seed,
        "rollout_seeds": rollout_seeds,
        "selection_rule": (
            "lowest inventory makespan among feasible sampled candidates; "
            "ties break by fewer sessions, then smaller rollout seed"
        ),
        "objective": "sum of session maximum march_ss_time_us, recomputed by evaluate_schedule",
        "methods": {},
    }
    if "greedy" in selected:
        report["methods"]["greedy"] = _policy_method(
            policy, inventory, rules, tensors, greedy=True, seed=policy_seed, label="greedy"
        )
    candidates = []
    if any(name in selected for name in ("sampled", "best_of_10", "best_of_50", "best_of_100")):
        for rollout_seed in rollout_seeds:
            candidates.append(
                _policy_method(
                    policy, inventory, rules, tensors, greedy=False, seed=rollout_seed, label="sampled"
                )
            )
        report["sampled_distribution"] = {
            "candidate_count": len(candidates),
            "makespan_ms": _spread([row["makespan_ms"] for row in candidates]),
            "sessions": _spread([row["sessions"] for row in candidates]),
            "feasible_count": sum(1 for row in candidates if row["feasible"]),
            "infeasible_count": sum(1 for row in candidates if not row["feasible"]),
            "candidates": candidates,
        }
    if "sampled" in selected:
        report["methods"]["sampled"] = candidates[0] if candidates else _missing_sample()
    for name, size in BEST_OF.items():
        if name not in selected:
            continue
        report["methods"][name] = _best_of(candidates, size)
    for algorithm in ("first_fit_decreasing", "longest_processing_time"):
        if algorithm not in selected:
            continue
        started = time.perf_counter()
        sessions, omitted, _elapsed = pack(inventory, rules, algorithm)
        decode_s = time.perf_counter() - started
        metrics = evaluate_schedule(sessions, omitted, inventory, rules, algorithm, decode_s, None)
        report["methods"][algorithm] = _summarize(metrics, None, decode_s, algorithm)
    return report


def _policy_method(policy, inventory, rules, tensors, *, greedy: bool, seed: int, label: str) -> dict:
    started = time.perf_counter()
    sessions, omitted = _decode(policy, inventory, rules, tensors, greedy=greedy, seed=seed)
    decode_s = time.perf_counter() - started
    metrics = evaluate_schedule(sessions, omitted, inventory, rules, label, decode_s, None)
    summary = _summarize(metrics, seed, decode_s, label)
    summary["greedy"] = greedy
    return summary


def _summarize(metrics: dict, rollout_seed: int | None, decode_s: float, method: str) -> dict:
    return {
        "method": method,
        "rollout_seed": rollout_seed,
        "makespan_ms": metrics["inventory_makespan_ms"],
        "makespan_us": metrics["inventory_makespan_us"],
        "sessions": metrics["total_sessions"],
        "feasible": metrics["feasible"],
        "feasibility_status": metrics["feasibility_status"],
        "constraint_violations": violation_count(metrics),
        "failure_reasons": _failure_reasons(metrics),
        "inference_time_s": round(decode_s, 6),
        "maximum_session_power_mw": metrics["maximum_session_power_mw"],
        "controller_conflicts": metrics["controller_conflicts"],
    }


def _failure_reasons(metrics: dict) -> list[str]:
    reasons = []
    if metrics["duplicate_memory_count"]:
        reasons.append(f"duplicate_memory_count={metrics['duplicate_memory_count']}")
    if metrics["unscheduled_memory_count"]:
        reasons.append(f"unscheduled_memory_count={metrics['unscheduled_memory_count']}")
    if metrics["power_validation"] == "enforced":
        powered = sum(1 for session in metrics["sessions"] if "power" in session["constraint_violations"])
        if powered:
            reasons.append(f"power_sessions={powered}")
    if metrics["controller_constraint_enabled"] and metrics["controller_conflicts"]:
        reasons.append(f"controller_conflicts={metrics['controller_conflicts']}")
    if metrics["zone_power_violations"]:
        reasons.append(f"zone_power_violations={metrics['zone_power_violations']}")
    if not metrics["feasible"] and not reasons:
        reasons.append(metrics["feasibility_status"])
    return reasons


def _best_of(candidates: list[dict], requested: int) -> dict:
    used = candidates[:requested]
    feasible = [row for row in used if row["feasible"]]
    infeasible = [row for row in used if not row["feasible"]]
    selected = None
    if feasible:
        selected = sorted(feasible, key=lambda row: (row["makespan_ms"], row["sessions"], row["rollout_seed"]))[0]
    return {
        "method": f"best_of_{requested}",
        "requested_rollouts": requested,
        "used_rollouts": len(used),
        "shortfall": max(0, requested - len(used)),
        "selected": None
        if selected is None
        else {
            "rollout_seed": selected["rollout_seed"],
            "makespan_ms": selected["makespan_ms"],
            "sessions": selected["sessions"],
            "feasible": True,
            "inference_time_s": selected["inference_time_s"],
        },
        "group_inference_time_s": round(sum(row["inference_time_s"] for row in used), 6),
        "infeasible_count": len(infeasible),
        "infeasible": [
            {"rollout_seed": row["rollout_seed"], "failure_reasons": row["failure_reasons"]} for row in infeasible
        ],
        "note": "Best-of-N is repeated sampling from the frozen stochastic policy, then selection. It is not a learned deterministic policy.",
    }


def _missing_sample() -> dict:
    return {
        "method": "sampled",
        "rollout_seed": None,
        "makespan_ms": None,
        "sessions": None,
        "feasible": None,
        "inference_time_s": None,
        "note": "No sampled rollout was generated because evaluation_rollouts is 0.",
    }


def _spread(values: list[float]) -> dict:
    array = np.asarray(values, dtype=np.float64)
    return {
        "count": int(array.size),
        "mean": None if array.size == 0 else round(float(array.mean()), 6),
        "std": None if array.size < 2 else round(float(array.std(ddof=1)), 6),
        "std_ddof": 1,
        "min": None if array.size == 0 else round(float(array.min()), 6),
        "median": None if array.size == 0 else round(float(np.median(array)), 6),
        "max": None if array.size == 0 else round(float(array.max()), 6),
    }
