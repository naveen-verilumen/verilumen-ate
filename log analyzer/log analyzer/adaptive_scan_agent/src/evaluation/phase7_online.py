"""Leave-one-die-out evaluation through the Phase 6 agent interface.

The agent sees a static prior, historical relationship tables, and the PASS/FAIL
result of each pattern after that pattern is selected. Structured labels are
applied by this harness after the observation, for metrics only.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np

from ml.phase3_data import N_PATTERNS, Catalog, load_catalog, project_root
from recommendation.phase4_engine import rank_patterns
from recommendation.phase4_eval import package_records, record_from_slots
from recommendation.phase4_relationships import HistoryRelationship
from recommendation.recommender import AdaptivePatternAgent, forest_naive_bayes_history
from simulation.pattern_simulator import PatternSimulator

EVALUATION_SEED = 42
METRIC_FIELDS = (
    "precision_at_5",
    "precision_at_10",
    "precision_at_20",
    "recall_at_5",
    "recall_at_10",
    "recall_at_20",
    "mean_rank",
    "mrr",
    "patterns_to_25pct",
    "patterns_to_50pct",
    "patterns_to_75pct",
    "patterns_to_90pct",
    "patterns_to_100pct",
)
PHASE5_METHODS = {
    "sequential": "sequential",
    "random": "random",
    "static_random_forest": "random_forest_static",
    "adaptive_agent": "random_forest_naive_bayes",
}


def run_online_session(
    agent: AdaptivePatternAgent,
    die_id: str,
    lot_id: str,
    compare_results: list[str],
    metric_label,
    static_order: list[int],
    fold: int = 0,
) -> dict:
    """Drive one die through the public agent methods.

    ``metric_label(pattern_id)`` is called only after ``observe`` and its
    return value is stored on the evaluation record. It is not an agent input.
    ``compare_results`` is indexed by pattern slot 0 for pattern id 1. Only the
    selected pattern's entry is revealed.
    """
    count = len(compare_results)
    if len(static_order) != count:
        raise ValueError("static order length does not match the die")
    agent.start_new_die(die_id, lot_id)
    state = agent.state
    if state is None or state.number_executed != 0:
        raise AssertionError("a new die must start with zero observations")
    simulator = PatternSimulator(compare_results)
    steps: list[dict] = []
    chosen_ids: list[int] = []
    previous_ranking: list[int] | None = None
    relative_ranking_changes = 0
    different_from_static = 0
    first_divergence = None
    structured_found = 0
    first_structured = None
    for step in range(1, count + 1):
        recommendation = agent.recommend_next(top_n=count)
        ranking = [pattern_id for pattern_id, _score, _rank in recommendation.top_patterns]
        if ranking[0] != recommendation.pattern_id:
            raise AssertionError("the public ranking does not start with the recommended pattern")
        if len(ranking) != state.number_remaining:
            raise AssertionError("recommend_next did not return every remaining pattern")
        if previous_ranking is not None:
            removal = [pattern_id for pattern_id in previous_ranking if pattern_id != chosen_ids[-1]]
            if ranking != removal:
                relative_ranking_changes += 1
        if recommendation.pattern_id != static_order[step - 1]:
            different_from_static += 1
            if first_divergence is None:
                first_divergence = step
        if step == 1 and recommendation.source != "static_prior":
            raise AssertionError("the first recommendation used current-die evidence")
        if step == 1 and recommendation.pattern_id != static_order[0]:
            raise AssertionError("the first recommendation is not the static prior top pattern")
        result = simulator.result_for(recommendation.pattern_id)
        agent.observe(recommendation.pattern_id, result)
        _assert_partition(state)
        structured_found += int(metric_label(recommendation.pattern_id))
        if first_structured is None and structured_found > 0:
            first_structured = step
        chosen_ids.append(recommendation.pattern_id)
        steps.append(
            {
                "fold": fold,
                "lot_id": lot_id,
                "die_id": die_id,
                "step": step,
                "pattern_id": recommendation.pattern_id,
                "agent_score": recommendation.score,
                "rank": recommendation.rank,
                "observation": result,
                "cumulative_observed_failures": state.number_observed_failures,
                "cumulative_observed_passes": state.number_observed_passes,
                "cumulative_structured_failures": structured_found,
                "remaining_patterns": state.number_remaining,
            }
        )
        previous_ranking = ranking
    if len(set(chosen_ids)) != count:
        raise AssertionError("a pattern was recommended more than once")
    return {
        "steps": steps,
        "pattern_ids": chosen_ids,
        "slots": [pattern_id - 1 for pattern_id in chosen_ids],
        "relative_ranking_changes": relative_ranking_changes,
        "recommendations_different_from_static": different_from_static,
        "first_divergence_step": first_divergence,
        "first_structured_failure_step": first_structured,
        "structured_failures_discovered": structured_found,
        "total_patterns_executed": count,
    }


def run_phase7(root: Path | None = None) -> dict:
    base = root or project_root()
    catalog = load_catalog(base)
    print("phase7 leave-one-die-out through AdaptivePatternAgent", flush=True)
    adaptive_slots: list[list[int]] = []
    static_slots: list[list[int]] = []
    sequential_slots = [list(range(N_PATTERNS)) for _ in range(catalog.n_dies)]
    random_slots = [_random_slots(die, EVALUATION_SEED) for die in range(catalog.n_dies)]
    adaptive_ids: list[list[int]] = []
    per_die: list[dict] = []
    prediction_rows: list[dict] = []
    for die in range(catalog.n_dies):
        history_indices = [index for index in range(catalog.n_dies) if index != die]
        prepared = forest_naive_bayes_history(catalog, holdout_index=die)
        _assert_history_excludes_holdout(catalog, die, history_indices, prepared.relationship)
        static_order = rank_patterns(prepared.prior, list(range(1, N_PATTERNS + 1)))
        compare = ["FAIL" if catalog.fail_records[die, slot] > 0 else "PASS" for slot in range(N_PATTERNS)]
        labels = catalog.label[die].astype(int)

        def metric_label(pattern_id: int, labels=labels) -> int:
            return int(labels[pattern_id - 1])

        agent = AdaptivePatternAgent(prepared)
        session = run_online_session(
            agent,
            catalog.die_key[die],
            catalog.lot_key[die],
            compare,
            metric_label,
            static_order,
            fold=die,
        )
        adaptive_slots.append(session["slots"])
        adaptive_ids.append(session["pattern_ids"])
        static_slots.append([pattern_id - 1 for pattern_id in static_order])
        prediction_rows.extend(session["steps"])
        per_die.append(_die_row(catalog, die, labels, session, static_slots[-1], adaptive_slots[-1]))
        print(
            f"phase7 fold {die} {catalog.lot_key[die]} {catalog.die_key[die]} "
            f"patterns_to_50 {per_die[-1]['adaptive_patterns_to_50pct']}",
            flush=True,
        )

    method_slots = {
        "sequential": sequential_slots,
        "random": random_slots,
        "static_random_forest": static_slots,
        "adaptive_agent": adaptive_slots,
    }
    method_metrics = {
        name: _packaged(catalog, slots) for name, slots in method_slots.items()
    }
    curves = {
        name: _mean_cumulative_counts(catalog, slots) for name, slots in method_slots.items()
    }
    reference_ids = _load_phase4_forest_orders(base / "reports" / "adaptive_predictions.csv", catalog)
    trace = _compare_orders(catalog, adaptive_ids, reference_ids)
    phase5 = _load_phase5_metrics(base / "reports" / "phase5_seed_results.csv")
    comparison = _compare_phase5(method_metrics, phase5)
    paired = _paired(per_die)
    payload = {
        "policy": "random_forest_static_prior_plus_naive_bayes",
        "agent_interface": [
            "start_new_die",
            "recommend_next",
            "observe",
        ],
        "scoring_engine": "recommendation.phase4_engine.AdaptiveRecommendationEngine",
        "observation": "compare PASS/FAIL from fail_records > 0, revealed only for the selected pattern",
        "evaluation_seed": EVALUATION_SEED,
        "seed_controls": (
            "Seed 42 controls only the random baseline via RandomState(42 + die index). "
            "The forest uses the existing pipeline random_state 42. The agent policy is deterministic."
        ),
        "dies": catalog.n_dies,
        "methods": method_metrics,
        "phase5_comparison": comparison,
        "phase4_trace_match": trace,
        "paired_patterns_to_50": paired,
        "adaptation": {
            "dies": catalog.n_dies,
            "dies_whose_sequence_differs_from_static": sum(
                row["recommendations_different_from_static"] > 0 for row in per_die
            ),
            "dies_with_relative_ranking_change": sum(row["relative_ranking_changes"] > 0 for row in per_die),
            "mean_relative_ranking_changes": float(np.mean([row["relative_ranking_changes"] for row in per_die])),
            "mean_recommendations_different_from_static": float(
                np.mean([row["recommendations_different_from_static"] for row in per_die])
            ),
        },
        "online_checks": {
            "first_recommendation_matches_static_prior": all(row["first_matches_static"] for row in per_die),
            "history_excludes_held_out_die": True,
            "no_duplicate_recommendations": True,
            "state_partition_holds_after_every_step": True,
        },
        "cumulative_at_50": {name: float(curve[49]) for name, curve in curves.items()},
    }
    payload["answers"] = _answers(payload)
    _write_outputs(base, payload, per_die, prediction_rows, curves)
    print(
        "phase7 adaptive patterns_to_50",
        method_metrics["adaptive_agent"]["patterns_to_50pct"],
        "trace_matches",
        trace["identical_dies"],
        flush=True,
    )
    return payload


def _assert_partition(state) -> None:
    executed = set(state.executed_patterns)
    unexecuted = set(state.unexecuted_patterns)
    if executed & unexecuted:
        raise AssertionError("a pattern is both executed and unexecuted")
    if executed | unexecuted != set(state.candidate_patterns):
        raise AssertionError("executed and unexecuted patterns do not cover the candidates")
    if state.number_executed != state.number_observed_passes + state.number_observed_failures:
        raise AssertionError("observation counts do not add up to executed patterns")


def _assert_history_excludes_holdout(catalog: Catalog, holdout: int, history: list[int], relationship: HistoryRelationship) -> None:
    if holdout in history or len(history) != catalog.n_dies - 1:
        raise AssertionError("held-out die leaked into the history index")
    if relationship.structured_labels.shape[0] != catalog.n_dies - 1:
        raise AssertionError("relationship tables do not have one row per history die")
    expected = HistoryRelationship.from_history(
        catalog.label[np.asarray(history, dtype=int)],
        (catalog.fail_records[np.asarray(history, dtype=int)] > 0).astype(np.uint8),
        catalog.vector_mask[np.asarray(history, dtype=int)],
    )
    if not np.array_equal(relationship.structured_labels, expected.structured_labels):
        raise AssertionError("relationship labels are not the history-only labels")
    if not np.allclose(relationship.llr_fail, expected.llr_fail):
        raise AssertionError("likelihood table changed when rebuilt from history only")


def _die_row(catalog: Catalog, die: int, labels: np.ndarray, session: dict, static_slots: list[int], adaptive_slots: list[int]) -> dict:
    static_metrics = _flatten(record_from_slots(labels, static_slots))
    adaptive_metrics = _flatten(record_from_slots(labels, adaptive_slots))
    difference = None
    if static_metrics["patterns_to_50pct"] is not None and adaptive_metrics["patterns_to_50pct"] is not None:
        difference = float(static_metrics["patterns_to_50pct"] - adaptive_metrics["patterns_to_50pct"])
    row = {
        "fold": die,
        "lot_id": catalog.lot_key[die],
        "die_id": catalog.die_key[die],
        "positives": int(labels.sum()),
        "total_patterns_executed": session["total_patterns_executed"],
        "structured_failures_discovered": session["structured_failures_discovered"],
        "first_structured_failure_step": session["first_structured_failure_step"],
        "first_matches_static": session["steps"][0]["pattern_id"] == static_slots[0] + 1,
        "first_divergence_step": session["first_divergence_step"],
        "recommendations_different_from_static": session["recommendations_different_from_static"],
        "relative_ranking_changes": session["relative_ranking_changes"],
        "static_patterns_to_50pct": static_metrics["patterns_to_50pct"],
        "adaptive_patterns_to_50pct": adaptive_metrics["patterns_to_50pct"],
        "difference_patterns_to_50pct": difference,
    }
    for field in METRIC_FIELDS:
        row[f"adaptive_{field}"] = adaptive_metrics[field]
        row[f"static_{field}"] = static_metrics[field]
    return row


def _flatten(record: dict) -> dict:
    at_k = record["at_k"]
    capture = record["capture"]
    return {
        "precision_at_5": at_k["precision_at_5"],
        "precision_at_10": at_k["precision_at_10"],
        "precision_at_20": at_k["precision_at_20"],
        "recall_at_5": at_k["recall_at_5"],
        "recall_at_10": at_k["recall_at_10"],
        "recall_at_20": at_k["recall_at_20"],
        "mean_rank": at_k["mean_rank_of_positives"],
        "mrr": at_k["mrr_first_positive"],
        "patterns_to_25pct": capture.get("patterns_to_25pct"),
        "patterns_to_50pct": capture.get("patterns_to_50pct"),
        "patterns_to_75pct": capture.get("patterns_to_75pct"),
        "patterns_to_90pct": capture.get("patterns_to_90pct"),
        "patterns_to_100pct": capture.get("patterns_to_100pct"),
    }


def _packaged(catalog: Catalog, slots_by_die: list[list[int]]) -> dict:
    records = [
        record_from_slots(catalog.label[die].astype(int), slots_by_die[die]) for die in range(catalog.n_dies)
    ]
    summary = package_records(records)
    return {
        "precision_at_5": summary["macro_precision_at_5_dies_with_positives"],
        "precision_at_10": summary["macro_precision_at_10_dies_with_positives"],
        "precision_at_20": summary["macro_precision_at_20_dies_with_positives"],
        "recall_at_5": summary["macro_recall_at_5_dies_with_positives"],
        "recall_at_10": summary["macro_recall_at_10_dies_with_positives"],
        "recall_at_20": summary["macro_recall_at_20_dies_with_positives"],
        "mean_rank": summary["mean_rank_of_positives"],
        "mrr": summary["mrr_first_positive"],
        "patterns_to_25pct": summary["patterns_to_25pct"],
        "patterns_to_50pct": summary["patterns_to_50pct"],
        "patterns_to_75pct": summary["patterns_to_75pct"],
        "patterns_to_90pct": summary["patterns_to_90pct"],
        "patterns_to_100pct": summary["patterns_to_100pct"],
    }


def _random_slots(die: int, seed: int) -> list[int]:
    scores = np.random.RandomState(int(seed) + int(die)).random(N_PATTERNS)
    order = rank_patterns(scores, list(range(1, N_PATTERNS + 1)))
    return [pattern_id - 1 for pattern_id in order]


def _mean_cumulative_counts(catalog: Catalog, slots_by_die: list[list[int]]) -> np.ndarray:
    curves = []
    for die, slots in enumerate(slots_by_die):
        labels = catalog.label[die].astype(int)
        if int(labels.sum()) == 0:
            continue
        curves.append(np.cumsum(labels[np.asarray(slots, dtype=int)]))
    if not curves:
        return np.zeros(N_PATTERNS, dtype=np.float64)
    return np.vstack(curves).mean(axis=0)


def _load_phase4_forest_orders(path: Path, catalog: Catalog) -> list[list[int]]:
    grouped: dict[tuple[str, str], dict[int, int]] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["split"] != "lodo" or row["static_model"] != "random_forest" or row["adaptive_method"] != "naive_bayes":
                continue
            grouped.setdefault((row["lot_id"], row["die_id"]), {})[int(row["step"])] = int(row["pattern_id"])
    orders = []
    for die in range(catalog.n_dies):
        steps = grouped[(catalog.lot_key[die], catalog.die_key[die])]
        if set(steps) != set(range(1, N_PATTERNS + 1)):
            raise AssertionError("saved forest + naive Bayes trace is missing steps")
        orders.append([steps[step] for step in range(1, N_PATTERNS + 1)])
    return orders


def _compare_orders(catalog: Catalog, actual: list[list[int]], reference: list[list[int]]) -> dict:
    identical = 0
    first = None
    for die, (got, expected) in enumerate(zip(actual, reference)):
        if got == expected:
            identical += 1
            continue
        if first is None:
            step = next(index for index, (left, right) in enumerate(zip(got, expected), start=1) if left != right)
            first = {
                "lot_id": catalog.lot_key[die],
                "die_id": catalog.die_key[die],
                "step": step,
                "phase7_pattern_id": got[step - 1],
                "phase4_pattern_id": expected[step - 1],
            }
    return {"dies": catalog.n_dies, "identical_dies": identical, "first_mismatch": first}


def _load_phase5_metrics(path: Path) -> dict[str, dict]:
    found = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if int(row["seed"]) != EVALUATION_SEED:
                continue
            found[row["method"]] = {field: float(row[field]) for field in METRIC_FIELDS}
    return found


def _compare_phase5(phase7: dict, phase5: dict) -> dict:
    compared = {}
    for phase7_name, phase5_name in PHASE5_METHODS.items():
        metrics = {}
        for field in METRIC_FIELDS:
            current = phase7[phase7_name][field]
            previous = phase5[phase5_name][field]
            metrics[field] = {
                "phase5": previous,
                "phase7": current,
                "difference": None if current is None or previous is None else float(current) - float(previous),
            }
        compared[phase7_name] = metrics
    return compared


def _paired(per_die: list[dict]) -> dict:
    values = [
        row["difference_patterns_to_50pct"]
        for row in per_die
        if row["difference_patterns_to_50pct"] is not None
    ]
    array = np.asarray(values, dtype=np.float64)
    improved = [row for row in per_die if row["difference_patterns_to_50pct"] is not None and row["difference_patterns_to_50pct"] > 0]
    hurt = [row for row in per_die if row["difference_patterns_to_50pct"] is not None and row["difference_patterns_to_50pct"] < 0]
    tied = [row for row in per_die if row["difference_patterns_to_50pct"] == 0]
    return {
        "n": int(array.size),
        "mean": float(array.mean()) if array.size else None,
        "std": float(array.std(ddof=0)) if array.size else None,
        "median": float(np.median(array)) if array.size else None,
        "min": float(array.min()) if array.size else None,
        "max": float(array.max()) if array.size else None,
        "improved": len(improved),
        "tied": len(tied),
        "hurt": len(hurt),
        "hurt_dies": [
            {
                "lot_id": row["lot_id"],
                "die_id": row["die_id"],
                "static_patterns_to_50pct": row["static_patterns_to_50pct"],
                "adaptive_patterns_to_50pct": row["adaptive_patterns_to_50pct"],
                "difference": row["difference_patterns_to_50pct"],
            }
            for row in sorted(hurt, key=lambda item: item["difference_patterns_to_50pct"])
        ],
    }


def _answers(payload: dict) -> list[str]:
    adaptive = payload["methods"]["adaptive_agent"]
    static = payload["methods"]["static_random_forest"]
    sequential = payload["methods"]["sequential"]
    random_metrics = payload["methods"]["random"]
    trace = payload["phase4_trace_match"]
    paired = payload["paired_patterns_to_50"]
    diff = payload["phase5_comparison"]["adaptive_agent"]["patterns_to_50pct"]["difference"]
    reproduced = trace["identical_dies"] == trace["dies"]
    advantage_50 = payload["cumulative_at_50"]["adaptive_agent"] - payload["cumulative_at_50"]["static_random_forest"]
    return [
        (
            f"On this synthetic dataset, the Phase 6 agent execution order matches the saved forest + Naive Bayes order on {trace['identical_dies']} of {trace['dies']} dies."
            if reproduced
            else (
                "On this synthetic dataset, the Phase 6 agent order differs from the saved forest + Naive Bayes trace. "
                f"The first mismatch is {trace['first_mismatch']}."
            )
        ),
        (
            f"On this synthetic dataset, leave-one-die-out forest + Naive Bayes through the agent reaches patterns-to-50% {_fmt(adaptive['patterns_to_50pct'])}, "
            f"precision at 10 {_fmt(adaptive['precision_at_10'], 3)}, and mean rank {_fmt(adaptive['mean_rank'], 1)}."
        ),
        (
            f"On this synthetic dataset, patterns-to-50% is {_fmt(adaptive['patterns_to_50pct'])} for the agent, "
            f"{_fmt(static['patterns_to_50pct'])} for static forest, {_fmt(random_metrics['patterns_to_50pct'])} for random seed {EVALUATION_SEED}, "
            f"and {_fmt(sequential['patterns_to_50pct'])} for sequential."
        ),
        (
            "Every held-out die's first recommendation equals the static forest top pattern and is labeled static_prior."
            if payload["online_checks"]["first_recommendation_matches_static_prior"]
            else "At least one held-out die's first recommendation differed from the static forest top pattern."
        ),
        (
            f"Relative ranking changes, beyond deleting the executed pattern, occur on {payload['adaptation']['dies_with_relative_ranking_change']} of {payload['adaptation']['dies']} dies. "
            f"The executed sequence differs from the frozen static sequence on {payload['adaptation']['dies_whose_sequence_differs_from_static']} dies."
        ),
        (
            "Hidden structured labels are applied only after observe, and the unit tests compare agents that see the same PASS/FAIL results with different hidden futures. "
            "Those futures are not arguments to observe."
        ),
        (
            f"The patterns-to-50% difference versus the Phase 5 seed-{EVALUATION_SEED} forest + Naive Bayes figure is {_fmt(diff, 4)}."
            if diff is not None
            else "Phase 5 patterns-to-50% could not be compared."
        ),
        (
            "The online policy and the saved Phase 4/5 forest + Naive Bayes execution order are the same on every die, so the metric gap is floating-point rounding of the same pattern sequence."
            if reproduced and diff is not None and abs(diff) < 1e-4
            else (
                "The difference is reported in phase4_trace_match and phase5_comparison. The harness did not edit either number."
            )
        ),
        f"On patterns-to-50%, adaptation is faster on {paired['improved']} dies that have structured failures.",
        f"Tied dies: {paired['tied']}. Slower dies: {paired['hurt']}.",
        (
            f"By step 50, the mean structured-failure count on the 27 positive dies is {_fmt(payload['cumulative_at_50']['adaptive_agent'])} for the agent and "
            f"{_fmt(payload['cumulative_at_50']['static_random_forest'])} for static forest. The agent is ahead by {_fmt(advantage_50)} structured failures on that average."
        ),
        (
            "This agent has been validated on the project's synthetic dataset. Its measured performance must not be interpreted as demonstrated production semiconductor test-time reduction. "
            "The compare PASS/FAIL signal follows the generated structured-versus-background gap. Phase 7 does not add a service, a dashboard, or a hardware interface."
        ),
    ]


def _write_outputs(base: Path, payload: dict, per_die: list[dict], steps: list[dict], curves: dict[str, np.ndarray]) -> None:
    report_dir = base / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    step_fields = [
        "fold",
        "lot_id",
        "die_id",
        "step",
        "pattern_id",
        "agent_score",
        "rank",
        "observation",
        "cumulative_observed_failures",
        "cumulative_observed_passes",
        "cumulative_structured_failures",
        "remaining_patterns",
    ]
    _write_csv(report_dir / "phase7_online_predictions.csv", steps, step_fields)
    per_die_fields = [
        "fold",
        "lot_id",
        "die_id",
        "positives",
        "total_patterns_executed",
        "structured_failures_discovered",
        "first_structured_failure_step",
        "first_matches_static",
        "first_divergence_step",
        "recommendations_different_from_static",
        "relative_ranking_changes",
        "static_patterns_to_50pct",
        "adaptive_patterns_to_50pct",
        "difference_patterns_to_50pct",
    ]
    for field in METRIC_FIELDS:
        per_die_fields.append(f"adaptive_{field}")
        per_die_fields.append(f"static_{field}")
    _write_csv(report_dir / "phase7_per_die_results.csv", per_die, per_die_fields)
    curve_rows = []
    for step in range(1, N_PATTERNS + 1):
        curve_rows.append(
            {
                "step": step,
                "sequential_cumulative_failures": float(curves["sequential"][step - 1]),
                "random_cumulative_failures": float(curves["random"][step - 1]),
                "static_rf_cumulative_failures": float(curves["static_random_forest"][step - 1]),
                "adaptive_cumulative_failures": float(curves["adaptive_agent"][step - 1]),
            }
        )
    _write_csv(
        report_dir / "phase7_cumulative_failures.csv",
        curve_rows,
        [
            "step",
            "sequential_cumulative_failures",
            "random_cumulative_failures",
            "static_rf_cumulative_failures",
            "adaptive_cumulative_failures",
        ],
    )
    (report_dir / "phase7_online_results.json").write_text(
        json.dumps(_json_ready(payload), indent=2),
        encoding="utf-8",
    )
    text = _render(payload)
    (report_dir / "phase7_online_report.md").write_text(text, encoding="utf-8")
    (base / "docs" / "PHASE7_ONLINE_AGENT_EVALUATION.md").write_text(text, encoding="utf-8")


def _render(payload: dict) -> str:
    lines = [
        "# Phase 7 online agent evaluation",
        "",
        "This agent has been validated on the project's synthetic dataset. Its measured performance must not be interpreted as demonstrated production semiconductor test-time reduction.",
        "",
        "The harness calls `AdaptivePatternAgent.start_new_die`, `recommend_next`, and `observe`. The simulator returns PASS or FAIL for the selected pattern. Structured labels are counted after that call and are not agent inputs.",
        "",
        "Historical knowledge for each fold is the existing random-forest pipeline and the Phase 4 Naive Bayes tables, fit on the other 53 dies. Hyperparameters are unchanged.",
        "",
        "## Answers",
        "",
    ]
    for index, answer in enumerate(payload["answers"], start=1):
        lines.append(f"{index}. {answer}")
        lines.append("")
    lines.extend(
        [
            "## Leave-one-die-out metrics",
            "",
            "Metrics are macro averages on the 27 dies with structured failures. Patterns-to-50% is the mean number of executed patterns required to reach half of those failures.",
            "",
            "| method | P@5 | P@10 | P@20 | R@10 | mean rank | MRR | patterns to 50% |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for name in ("sequential", "random", "static_random_forest", "adaptive_agent"):
        row = payload["methods"][name]
        lines.append(
            f"| {name} | {_fmt(row['precision_at_5'], 3)} | {_fmt(row['precision_at_10'], 3)} | {_fmt(row['precision_at_20'], 3)} "
            f"| {_fmt(row['recall_at_10'], 3)} | {_fmt(row['mean_rank'], 1)} | {_fmt(row['mrr'], 3)} | {_fmt(row['patterns_to_50pct'])} |"
        )
    diff = payload["phase5_comparison"]["adaptive_agent"]["patterns_to_50pct"]
    lines.extend(
        [
            "",
            "## Phase 5 comparison",
            "",
            f"- Phase 5 forest + Naive Bayes patterns to 50%: {_fmt(diff['phase5'])}",
            f"- Phase 7 agent patterns to 50%: {_fmt(diff['phase7'])}",
            f"- Difference, Phase 7 minus Phase 5: {_fmt(diff['difference'], 4)}",
            f"- Identical execution orders versus the saved forest + Naive Bayes trace: {payload['phase4_trace_match']['identical_dies']} of {payload['phase4_trace_match']['dies']}",
            "",
            "## Adaptation",
            "",
            f"- Dies whose executed sequence differs from static forest: {payload['adaptation']['dies_whose_sequence_differs_from_static']}",
            f"- Dies with a ranking change beyond deletion: {payload['adaptation']['dies_with_relative_ranking_change']}",
            f"- Faster patterns-to-50%: {payload['paired_patterns_to_50']['improved']}",
            f"- Tied: {payload['paired_patterns_to_50']['tied']}",
            f"- Slower: {payload['paired_patterns_to_50']['hurt']}",
            "",
            "A relative ranking change is a change in the order of patterns that are still unexecuted. Removing the executed pattern from an otherwise frozen list has a change count of zero.",
            "",
            "## Mean structured failures found by step 50",
            "",
            "The average is over the 27 dies with structured failures.",
            "",
        ]
    )
    for name, value in payload["cumulative_at_50"].items():
        lines.append(f"- {name}: {_fmt(value)}")
    lines.extend(
        [
            "",
            "## Online checks recorded by the run",
            "",
        ]
    )
    for name, value in payload["online_checks"].items():
        lines.append(f"- `{name}`: {value}")
    lines.extend(
        [
            "",
            "## Artifacts",
            "",
            "- `reports/phase7_online_results.json`",
            "- `reports/phase7_online_report.md`",
            "- `reports/phase7_online_predictions.csv`",
            "- `reports/phase7_cumulative_failures.csv`",
            "- `reports/phase7_per_die_results.csv`",
            "- `docs/PHASE7_ONLINE_AGENT_EVALUATION.md`",
            "",
        ]
    )
    return "\n".join(lines)


def _write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            payload = {}
            for field in fieldnames:
                value = row.get(field)
                if isinstance(value, float):
                    payload[field] = f"{value:.6f}"
                else:
                    payload[field] = value
            writer.writerow(payload)


def _json_ready(value):
    if isinstance(value, dict):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_ready(item) for item in value]
    if isinstance(value, np.ndarray):
        return _json_ready(value.tolist())
    if isinstance(value, np.floating):
        return float(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, float):
        return round(value, 6)
    return value


def _fmt(value, digits: int = 2) -> str:
    if value is None:
        return "undefined"
    return f"{float(value):.{digits}f}"
