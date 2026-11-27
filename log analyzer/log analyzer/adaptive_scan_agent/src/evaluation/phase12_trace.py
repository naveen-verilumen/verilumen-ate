"""End-to-end decision trace for one ML Adaptive recommendation.

The forest is refit with the live pipeline for LOT_1/DIE_04. Tree paths,
probabilities, and the Naive Bayes update are read from that fit and from the
existing agent. This module does not change a production policy or dataset.
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from ml.dataset_paths import hash_raw_sidecar, iter_unfollowed
from ml.phase3_data import N_PATTERNS, feature_columns, load_catalog, project_root
from ml.phase3_eval import fit_predict, forest_pipeline, holdout_matrix, ranks_from_scores, training_matrix
from recommendation.frequency_policy import POLICY_RANDOM_FOREST_NAIVE_BAYES, structured_failure_count_and_rate
from recommendation.phase4_engine import rank_patterns
from recommendation.phase4_relationships import LAPLACE_ALPHA, PROBABILITY_CLIP, HistoryRelationship, logit, sigmoid
from recommendation.policies import DEFAULT_DASHBOARD_POLICY
from recommendation.recommender import AdaptiveHistory, AdaptivePatternAgent, _relationship_from_history

LOT_ID = "LOT_1"
DIE_ID = "DIE_04"
FOCUS_PATTERNS = (38, 45, 110, 100)
NB_FOCUS_PATTERNS = (110, 18, 11, 142, 176)
SEQUENCE_STEPS = 5
PROBABILITY_TOLERANCE = 1e-6
NB_TOLERANCE = 1e-5

# Full-precision values reproduced by the Phase 10 audit. The trace recalculates
# them and fails if this fit does not match.
EXPECTED_PROBABILITY = {
    38: 0.5735525488814317,
    45: 0.5505318207419861,
    110: 0.5493153054396308,
    100: 0.2661142735418484,
}
EXPECTED_RANK = {38: 1, 45: 2, 110: 3, 100: 160}
EXPECTED_P38_TREES_AT_LEAST_HALF = 77
EXPECTED_P110_PASS_COUNTS = {
    "structured_dies": 4,
    "not_structured_dies": 49,
    "pass_among_structured": 4,
    "pass_among_not_structured": 19,
}

FREQUENCY_FEATURES = (
    "historical_structured_failure_count",
    "historical_structured_failure_rate",
)
SEVERITY_FEATURE = "historical_mean_fail_records_on_structured_hits"
LOT_FEATURES = (
    "historical_structured_lot_count",
    "same_lot_historical_structured_failure_count",
    "same_lot_historical_structured_failure_rate",
)

FEATURE_TEXT = {
    "pattern_id": "The pattern number, 1 through 200.",
    "historical_structured_failure_count": "How many history dies have a structured failure on this pattern.",
    "historical_structured_failure_rate": "That count divided by the number of history dies.",
    "historical_structured_lot_count": "How many distinct history lots contain at least one structured failure on this pattern.",
    "historical_mean_fail_records_on_structured_hits": "Average fail-record count on history dies where this pattern was a structured failure.",
    "same_lot_historical_structured_failure_count": "Structured-failure count using only other dies from the target die's lot.",
    "same_lot_historical_structured_failure_rate": "That same-lot count divided by the number of same-lot history dies.",
}


def run_phase12_trace(root: Path | None = None) -> dict:
    """Fit the live forest for LOT_1/DIE_04 and trace one adaptive update."""
    base = root or project_root()
    before = _fingerprint(base)
    if DEFAULT_DASHBOARD_POLICY != "ml_adaptive":
        raise RuntimeError("production default is not ml_adaptive")
    catalog = load_catalog(base)
    holdout = _locate(catalog, LOT_ID, DIE_ID)
    history = [index for index in range(catalog.n_dies) if index != holdout]
    names = tuple(feature_columns(True))
    if len(names) != 30:
        raise AssertionError(f"expected 30 features, found {len(names)}")
    if holdout in history or len(history) != 53:
        raise AssertionError("LOT_1/DIE_04 history is not the other 53 dies")

    raw_features, holdout_labels = holdout_matrix(catalog, holdout, history, True)
    train_x, train_y = training_matrix(catalog, history, True)
    pipeline, probabilities = fit_predict(forest_pipeline(), train_x, train_y, raw_features)
    imputed = np.asarray(pipeline.named_steps["imputer"].transform(raw_features), dtype=np.float64)
    ranks = ranks_from_scores(probabilities)
    rows = np.asarray(history, dtype=int)
    relationship = _relationship_from_history(catalog, rows)
    count, rate = structured_failure_count_and_rate(catalog.label[rows])
    if relationship.structured_labels.shape[0] != 53:
        raise AssertionError("relationship rows are not the 53 history dies")
    if np.array_equal(relationship.structured_labels, catalog.label[holdout][None, :]):
        raise AssertionError("the held-out label row was stored as the relationship")

    tree_rows = _tree_prediction_rows(pipeline, imputed)
    summaries = _tree_summaries(tree_rows, probabilities)
    paths = _all_paths(pipeline, imputed, names)
    selected = _select_trees(summaries)
    importance = _importance(pipeline, names)
    shap = _shap(pipeline, imputed, names, raw_features)
    order = rank_patterns(probabilities, list(range(1, N_PATTERNS + 1)))
    agent_history = AdaptiveHistory(
        prior=probabilities,
        relationship=relationship,
        policy=POLICY_RANDOM_FOREST_NAIVE_BAYES,
        structured_failure_count=count,
        structured_failure_rate=rate,
        history_size=len(history),
    )
    stored_compare = "FAIL" if catalog.fail_records[holdout, 37] > 0 else "PASS"
    worked = _p110_pass_update(probabilities, relationship, count, rate)
    sequence, nb_rows = _sequence(agent_history, catalog, holdout, probabilities, relationship, count, rate)
    _check_engine_matches_formula(worked, sequence)
    reproduction = _reproduction(probabilities, ranks, summaries, worked)
    _require_reproduction(reproduction)

    payload = {
        "lot_id": LOT_ID,
        "die_id": DIE_ID,
        "holdout_index": holdout,
        "n_history_dies": len(history),
        "n_patterns": N_PATTERNS,
        "n_features": len(names),
        "n_training_rows": int(train_x.shape[0]),
        "target": "structured_pattern_failure",
        "target_definition": "1 means the history die has a structured failure on that pattern. 0 means it does not.",
        "holdout_labels_used_for_training": False,
        "holdout_positive_patterns": int(holdout_labels.sum()),
        "model_source": "refit with forest_pipeline for this held-out die; no saved forest is loaded",
        "model": _model_config(pipeline),
        "feature_names": list(names),
        "feature_groups": _feature_group_lists(names),
        "focus_features": _focus_feature_table(names, raw_features, imputed, probabilities, ranks, count, rate),
        "importance": importance,
        "trees": summaries,
        "selected_trees": selected,
        "shap": shap,
        "initial_ranking": _initial_rows(order, probabilities, count, rate, limit=20),
        "stored_p38_compare": stored_compare,
        "worked_observation": worked,
        "naive_bayes": {
            "observations": sequence,
            "candidate_updates": nb_rows,
        },
        "recommendation_sequence": sequence,
        "rf": {
            "n_trees": 100,
            "features": list(names),
            "patterns": _rf_pattern_block(tree_rows, paths, summaries, probabilities, ranks, count, rate),
        },
        "reproduction": reproduction,
        "production_policy": DEFAULT_DASHBOARD_POLICY,
    }
    if _fingerprint(base) != before:
        raise RuntimeError("building the trace changed a protected file")
    payload["_agent_history"] = agent_history
    payload["_tree_prediction_rows"] = tree_rows
    payload["_tree_path_rows"] = _path_csv_rows(paths)
    payload["_nb_csv_rows"] = nb_rows
    payload["_importance_rows"] = importance["rows"]
    return payload


def write_phase12_reports(results: dict, root: Path | None = None) -> None:
    """Write the Phase 12 trace files and leave older reports untouched."""
    base = root or project_root()
    before = _fingerprint(base)
    reports = base / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    text = _markdown(results)
    (base / "docs" / "PHASE12_END_TO_END_DECISION_TRACE.md").write_text(text, encoding="utf-8")
    (reports / "phase12_decision_trace.md").write_text(text, encoding="utf-8")
    public = {key: value for key, value in results.items() if not key.startswith("_")}
    (reports / "phase12_decision_trace.json").write_text(
        json.dumps(_jsonable(public), indent=2) + "\n",
        encoding="utf-8",
    )
    _write_csv(
        reports / "phase12_tree_predictions.csv",
        results["_tree_prediction_rows"],
        ("tree_index", "pattern_id", "class_0_probability", "class_1_probability", "predicted_class"),
    )
    _write_csv(
        reports / "phase12_tree_paths.csv",
        results["_tree_path_rows"],
        ("tree_index", "pattern_id", "step", "feature", "feature_value", "threshold", "direction", "node_id"),
    )
    _write_csv(
        reports / "phase12_naive_bayes_trace.csv",
        results["_nb_csv_rows"],
        (
            "step",
            "candidate_pattern",
            "prior_probability",
            "prior_log_odds",
            "observed_pattern",
            "observed_result",
            "p_observation_given_candidate_structured",
            "p_observation_given_candidate_not_structured",
            "likelihood_ratio",
            "log_likelihood_ratio",
            "updated_log_odds",
            "updated_probability",
            "rank_before",
            "rank_after",
        ),
    )
    _write_csv(
        reports / "phase12_feature_importance.csv",
        results["_importance_rows"],
        ("feature", "importance", "rank", "feature_group"),
    )
    if _fingerprint(base) != before:
        raise RuntimeError("writing the Phase 12 trace changed a protected file")


def _locate(catalog, lot_id: str, die_id: str) -> int:
    for index, (lot, die) in enumerate(zip(catalog.lot_key, catalog.die_key)):
        if lot == lot_id and die == die_id:
            return index
    raise KeyError(f"{lot_id}/{die_id} is not in the catalog")


def _model_config(pipeline) -> dict:
    forest = pipeline.named_steps["clf"]
    return {
        "n_estimators": int(forest.n_estimators),
        "max_depth": int(forest.max_depth),
        "min_samples_leaf": int(forest.min_samples_leaf),
        "class_weight": str(forest.class_weight),
        "random_state": int(forest.random_state),
        "n_jobs": int(forest.n_jobs),
        "imputer": pipeline.named_steps["imputer"].strategy,
    }


def _tree_prediction_rows(pipeline, imputed: np.ndarray) -> list[dict]:
    forest = pipeline.named_steps["clf"]
    rows = []
    for tree_index, tree in enumerate(forest.estimators_):
        for pattern_id in FOCUS_PATTERNS:
            proba = tree.predict_proba(imputed[pattern_id - 1].reshape(1, -1))[0]
            classes = [int(label) for label in tree.classes_]
            class_0 = float(proba[classes.index(0)]) if 0 in classes else 0.0
            class_1 = float(proba[classes.index(1)]) if 1 in classes else 0.0
            rows.append(
                {
                    "tree_index": tree_index,
                    "pattern_id": pattern_id,
                    "class_0_probability": class_0,
                    "class_1_probability": class_1,
                    "predicted_class": int(classes[int(np.argmax(proba))]),
                }
            )
    return rows


def _tree_summaries(rows: list[dict], probabilities: np.ndarray) -> dict[str, dict]:
    summaries = {}
    for pattern_id in FOCUS_PATTERNS:
        values = np.asarray(
            [row["class_1_probability"] for row in rows if row["pattern_id"] == pattern_id],
            dtype=np.float64,
        )
        if values.size != 100:
            raise AssertionError(f"P{pattern_id} does not have 100 tree probabilities")
        summaries[str(pattern_id)] = {
            "pattern_id": pattern_id,
            "rf_probability": float(probabilities[pattern_id - 1]),
            "tree_probability_sum": float(values.sum()),
            "mean": float(values.mean()),
            "median": float(np.median(values)),
            "std": float(values.std(ddof=0)),
            "min": float(values.min()),
            "max": float(values.max()),
            "count_at_least_half": int(np.sum(values >= 0.5)),
            "mean_minus_forest": float(values.mean() - probabilities[pattern_id - 1]),
            "tree_probabilities": [float(value) for value in values],
        }
    return summaries


def _all_paths(pipeline, imputed: np.ndarray, names: tuple[str, ...]) -> dict[str, list[dict]]:
    forest = pipeline.named_steps["clf"]
    paths = {str(pattern_id): [] for pattern_id in FOCUS_PATTERNS}
    for tree_index, tree in enumerate(forest.estimators_):
        for pattern_id in FOCUS_PATTERNS:
            steps, leaf = _walk_tree(tree, imputed[pattern_id - 1], names)
            paths[str(pattern_id)].append(
                {
                    "tree_index": tree_index,
                    "pattern_id": pattern_id,
                    "steps": steps,
                    "leaf": leaf,
                }
            )
    return paths


def _walk_tree(tree, row: np.ndarray, names: tuple[str, ...]) -> tuple[list[dict], dict]:
    state = tree.tree_
    node = 0
    steps = []
    seen = 0
    while int(state.feature[node]) >= 0 and seen <= int(state.node_count):
        feature_index = int(state.feature[node])
        threshold = float(state.threshold[node])
        sample = float(row[feature_index])
        go_left = sample <= threshold
        steps.append(
            {
                "step": seen + 1,
                "node_id": int(node),
                "feature": names[feature_index],
                "feature_value": sample,
                "threshold": threshold,
                "direction": "left" if go_left else "right",
            }
        )
        node = int(state.children_left[node] if go_left else state.children_right[node])
        seen += 1
    weights = np.asarray(state.value[node], dtype=np.float64).reshape(-1)
    total = float(weights.sum())
    return steps, {
        "leaf_node_id": int(node),
        "n_node_samples": int(state.n_node_samples[node]),
        "weighted_class_0": float(weights[0]),
        "weighted_class_1": float(weights[1]) if weights.size > 1 else 0.0,
        "class_1_probability": float(weights[1] / total) if weights.size > 1 and total else 0.0,
    }


def _select_trees(summaries: dict[str, dict]) -> dict[str, int]:
    p38 = np.asarray(summaries["38"]["tree_probabilities"], dtype=np.float64)
    p100 = np.asarray(summaries["100"]["tree_probabilities"], dtype=np.float64)
    return {
        "p38_support": _extreme_index(p38, "max"),
        "p38_middle": _median_index(p38),
        "p38_reject": _extreme_index(p38, "min"),
        "p100_support": _extreme_index(p100, "max"),
        "p100_reject": _extreme_index(p100, "min"),
    }


def _extreme_index(values: np.ndarray, which: str) -> int:
    target = float(values.max() if which == "max" else values.min())
    matches = np.flatnonzero(np.isclose(values, target))
    return int(matches[0])


def _median_index(values: np.ndarray) -> int:
    median = float(np.median(values))
    return int(np.argmin(np.abs(values - median)))


def _importance(pipeline, names: tuple[str, ...]) -> dict:
    values = np.asarray(pipeline.named_steps["clf"].feature_importances_, dtype=np.float64)
    order = np.argsort(-values, kind="mergesort")
    rows = []
    for rank, index in enumerate(order, start=1):
        rows.append(
            {
                "feature": names[index],
                "importance": float(values[index]),
                "rank": rank,
                "feature_group": _group(names[index]),
            }
        )
    groups = {}
    for group in ("pattern_identity", "frequency", "lot", "severity", "vector"):
        groups[group] = float(sum(row["importance"] for row in rows if row["feature_group"] == group))
    same_lot = float(
        sum(
            row["importance"]
            for row in rows
            if row["feature"]
            in {
                "same_lot_historical_structured_failure_count",
                "same_lot_historical_structured_failure_rate",
            }
        )
    )
    return {
        "rows": rows,
        "groups": groups,
        "same_lot_only": same_lot,
        "historical_lot_count_only": float(
            next(row["importance"] for row in rows if row["feature"] == "historical_structured_lot_count")
        ),
        "wording": "Importance measures how much the forest uses a feature to separate training rows. It is not a causal effect.",
    }


def _group(name: str) -> str:
    if name in FREQUENCY_FEATURES:
        return "frequency"
    if name == SEVERITY_FEATURE:
        return "severity"
    if name == "pattern_id":
        return "pattern_identity"
    if name in LOT_FEATURES:
        return "lot"
    if name.startswith("hist_vector_"):
        return "vector"
    raise ValueError(name)


def _feature_group_lists(names: tuple[str, ...]) -> dict[str, list[str]]:
    grouped = {
        "pattern_identity": [],
        "frequency": [],
        "historical_lot": [],
        "severity": [],
        "vector": [],
        "same_lot": [],
    }
    for name in names:
        if name == "pattern_id":
            grouped["pattern_identity"].append(name)
        elif name in FREQUENCY_FEATURES:
            grouped["frequency"].append(name)
        elif name == "historical_structured_lot_count":
            grouped["historical_lot"].append(name)
        elif name == SEVERITY_FEATURE:
            grouped["severity"].append(name)
        elif name.startswith("hist_vector_"):
            grouped["vector"].append(name)
        else:
            grouped["same_lot"].append(name)
    return grouped


def _focus_feature_table(names, raw, imputed, probabilities, ranks, count, rate) -> list[dict]:
    rows = []
    for pattern_id in FOCUS_PATTERNS:
        slot = pattern_id - 1
        values = {}
        for index, name in enumerate(names):
            values[name] = float(imputed[slot, index])
        rows.append(
            {
                "pattern_id": pattern_id,
                "rf_probability": float(probabilities[slot]),
                "rank": int(ranks[slot]),
                "historical_count": float(count[slot]),
                "historical_rate": float(rate[slot]),
                "imputed_equals_raw": bool(np.allclose(imputed[slot], raw[slot], equal_nan=True)),
                "features": values,
            }
        )
    return rows


def _initial_rows(order: list[int], probabilities, count, rate, limit: int) -> list[dict]:
    rows = []
    for rank, pattern_id in enumerate(order[:limit], start=1):
        slot = pattern_id - 1
        rows.append(
            {
                "rank": rank,
                "pattern_id": pattern_id,
                "rf_probability": float(probabilities[slot]),
                "historical_count": float(count[slot]),
                "historical_rate": float(rate[slot]),
            }
        )
    return rows


def _p110_pass_update(probabilities, relationship: HistoryRelationship, count, rate) -> dict:
    observed = 38
    candidate = 110
    labels = relationship.structured_labels[:, candidate - 1] > 0
    passed = relationship.compare_fail[:, observed - 1] <= 0
    structured = int(labels.sum())
    not_structured = int((~labels).sum())
    pass_structured = int(np.sum(passed & labels))
    pass_not = int(np.sum(passed & ~labels))
    alpha = float(LAPLACE_ALPHA)
    p_structured = (pass_structured + alpha) / (structured + 2.0 * alpha)
    p_not = (pass_not + alpha) / (not_structured + 2.0 * alpha)
    ratio = p_structured / p_not
    manual_llr = float(np.log(ratio))
    table_llr = float(relationship.llr_pass[observed - 1, candidate - 1])
    prior = float(probabilities[candidate - 1])
    prior_log_odds = float(logit(np.asarray([prior]))[0])
    updated_log_odds = prior_log_odds + table_llr
    updated = float(sigmoid(np.asarray([updated_log_odds]))[0])
    return {
        "observed_pattern": observed,
        "observed_result": "PASS",
        "candidate_pattern": candidate,
        "structured_dies": structured,
        "not_structured_dies": not_structured,
        "pass_among_structured": pass_structured,
        "pass_among_not_structured": pass_not,
        "laplace_alpha": alpha,
        "p_observation_given_structured": p_structured,
        "p_observation_given_not_structured": p_not,
        "likelihood_ratio": ratio,
        "manual_log_likelihood_ratio": manual_llr,
        "table_log_likelihood_ratio": table_llr,
        "prior_probability": prior,
        "prior_log_odds": prior_log_odds,
        "updated_log_odds": updated_log_odds,
        "updated_probability": updated,
        "historical_count": float(count[candidate - 1]),
        "historical_rate": float(rate[candidate - 1]),
        "probability_clip": PROBABILITY_CLIP,
    }


def _sequence(agent_history, catalog, holdout: int, probabilities, relationship, count, rate) -> tuple[list[dict], list[dict]]:
    agent = AdaptivePatternAgent(agent_history)
    agent.start_new_die(DIE_ID, LOT_ID)
    cumulative = np.zeros(N_PATTERNS, dtype=np.float64)
    sequence = []
    csv_rows = []
    static_order = rank_patterns(probabilities, list(range(1, N_PATTERNS + 1)))
    for step in range(1, SEQUENCE_STEPS + 1):
        recommendation = agent.recommend_next(top_n=N_PATTERNS)
        ranking = [pattern_id for pattern_id, _score, _rank in recommendation.top_patterns]
        chosen = recommendation.pattern_id
        if step == 1:
            result = "PASS"
            source = "worked Naive Bayes observation"
        else:
            result = "FAIL" if catalog.fail_records[holdout, chosen - 1] > 0 else "PASS"
            source = "stored compare channel for the pattern just selected"
        before_scores = {pattern_id: score for pattern_id, score, _rank in recommendation.top_patterns}
        removal = [pattern_id for pattern_id in ranking if pattern_id != chosen]
        agent.observe(chosen, result)
        after = agent.recommend_next(top_n=N_PATTERNS)
        after_ranking = [pattern_id for pattern_id, _score, _rank in after.top_patterns]
        after_scores = {pattern_id: score for pattern_id, score, _rank in after.top_patterns}
        incremental = _observation_llr(relationship, chosen, result)
        cumulative = cumulative + incremental
        rank_before = {pattern_id: rank for rank, pattern_id in enumerate(ranking, start=1)}
        rank_after = {pattern_id: rank for rank, pattern_id in enumerate(after_ranking, start=1)}
        removal_rank = {pattern_id: rank for rank, pattern_id in enumerate(removal, start=1)}
        focus_ids = list(dict.fromkeys([*NB_FOCUS_PATTERNS, after_ranking[0], chosen]))
        focus = []
        for pattern_id in focus_ids:
            if pattern_id not in rank_before:
                continue
            focus.append(
                _candidate_math(
                    step,
                    pattern_id,
                    chosen,
                    result,
                    probabilities,
                    relationship,
                    cumulative,
                    incremental,
                    before_scores,
                    after_scores,
                    rank_before,
                    rank_after,
                    removal_rank,
                    count,
                    rate,
                )
            )
        for pattern_id in after_ranking:
            csv_rows.append(
                _candidate_math(
                    step,
                    pattern_id,
                    chosen,
                    result,
                    probabilities,
                    relationship,
                    cumulative,
                    incremental,
                    before_scores,
                    after_scores,
                    rank_before,
                    rank_after,
                    removal_rank,
                    count,
                    rate,
                )
            )
        sequence.append(
            {
                "step": step,
                "executed_pattern": chosen,
                "observed_result": result,
                "observation_source": source,
                "previous_score": float(before_scores[chosen]),
                "source": recommendation.source,
                "nb_llr_on_next": float(incremental[after_ranking[0] - 1]),
                "new_score": float(after_scores[after_ranking[0]]),
                "new_rank": 1,
                "next_recommendation": after_ranking[0],
                "ranking_changed_beyond_removal": after_ranking != removal,
                "focus": focus,
            }
        )
        static_order = [pattern_id for pattern_id in static_order if pattern_id != chosen]
    return sequence, csv_rows


def _observation_llr(relationship: HistoryRelationship, pattern_id: int, result: str) -> np.ndarray:
    table = relationship.llr_pass if result == "PASS" else relationship.llr_fail
    return np.asarray(table[pattern_id - 1], dtype=np.float64)


def _candidate_math(
    step,
    pattern_id,
    observed,
    result,
    probabilities,
    relationship,
    cumulative,
    incremental,
    before_scores,
    after_scores,
    rank_before,
    rank_after,
    removal_rank,
    count,
    rate,
) -> dict:
    slot = pattern_id - 1
    labels = relationship.structured_labels[:, slot] > 0
    if result == "PASS":
        event = relationship.compare_fail[:, observed - 1] <= 0
    else:
        event = relationship.compare_fail[:, observed - 1] > 0
    structured = int(labels.sum())
    not_structured = int((~labels).sum())
    event_structured = int(np.sum(event & labels))
    event_not = int(np.sum(event & ~labels))
    alpha = float(LAPLACE_ALPHA)
    p_structured = (event_structured + alpha) / (structured + 2.0 * alpha)
    p_not = (event_not + alpha) / (not_structured + 2.0 * alpha)
    prior = float(probabilities[slot])
    prior_log_odds = float(logit(np.asarray([prior]))[0])
    updated_log_odds = prior_log_odds + float(cumulative[slot])
    updated = float(sigmoid(np.asarray([updated_log_odds]))[0])
    return {
        "step": step,
        "candidate_pattern": pattern_id,
        "prior_probability": prior,
        "prior_log_odds": prior_log_odds,
        "observed_pattern": observed,
        "observed_result": result,
        "p_observation_given_candidate_structured": p_structured,
        "p_observation_given_candidate_not_structured": p_not,
        "likelihood_ratio": p_structured / p_not,
        "log_likelihood_ratio": float(incremental[slot]),
        "updated_log_odds": updated_log_odds,
        "updated_probability": updated,
        "displayed_score_before": None if pattern_id not in before_scores else float(before_scores[pattern_id]),
        "displayed_score_after": None if pattern_id not in after_scores else float(after_scores[pattern_id]),
        "rank_before": rank_before.get(pattern_id),
        "rank_after_removal_only": removal_rank.get(pattern_id),
        "rank_after": rank_after.get(pattern_id),
        "historical_count": float(count[slot]),
        "historical_rate": float(rate[slot]),
    }


def _check_engine_matches_formula(worked: dict, sequence: list[dict]) -> None:
    if abs(worked["manual_log_likelihood_ratio"] - worked["table_log_likelihood_ratio"]) > 1e-9:
        raise RuntimeError(
            "manual Laplace log-likelihood ratio does not match the relationship table: "
            f"{worked['manual_log_likelihood_ratio']} vs {worked['table_log_likelihood_ratio']}"
        )
    first = sequence[0]
    if first["executed_pattern"] != 38 or first["observed_result"] != "PASS":
        raise RuntimeError("the worked sequence did not start by observing PASS on P38")
    if first["source"] != "static_prior":
        raise RuntimeError("the first recommendation was not the static forest prior")
    p110 = next(row for row in first["focus"] if row["candidate_pattern"] == 110)
    if abs(p110["updated_probability"] - worked["updated_probability"]) > 1e-9:
        raise RuntimeError("P110 sequence probability left the worked Laplace update")
    if p110["displayed_score_after"] is None or abs(p110["displayed_score_after"] - p110["updated_probability"]) > 1e-8:
        raise RuntimeError("agent score after the PASS does not match sigmoid(logit(prior) + LLR)")


def _reproduction(probabilities, ranks, summaries, worked) -> dict:
    return {
        "p38_probability": float(probabilities[37]),
        "p38_rank": int(ranks[37]),
        "p38_trees_at_least_half": summaries["38"]["count_at_least_half"],
        "p45_probability": float(probabilities[44]),
        "p45_rank": int(ranks[44]),
        "p110_probability": float(probabilities[109]),
        "p110_rank": int(ranks[109]),
        "p100_probability": float(probabilities[99]),
        "p100_rank": int(ranks[99]),
        "p110_llr": worked["table_log_likelihood_ratio"],
        "p110_updated_probability": worked["updated_probability"],
        "p110_counts": {
            "structured_dies": worked["structured_dies"],
            "not_structured_dies": worked["not_structured_dies"],
            "pass_among_structured": worked["pass_among_structured"],
            "pass_among_not_structured": worked["pass_among_not_structured"],
        },
    }


def _require_reproduction(reproduction: dict) -> None:
    mismatches = []
    for pattern_id, expected in EXPECTED_PROBABILITY.items():
        actual = reproduction[f"p{pattern_id}_probability"]
        if abs(actual - expected) > PROBABILITY_TOLERANCE:
            mismatches.append(f"P{pattern_id} probability {actual:.12f} != {expected:.12f}")
        actual_rank = reproduction[f"p{pattern_id}_rank"]
        if actual_rank != EXPECTED_RANK[pattern_id]:
            mismatches.append(f"P{pattern_id} rank {actual_rank} != {EXPECTED_RANK[pattern_id]}")
    if reproduction["p38_trees_at_least_half"] != EXPECTED_P38_TREES_AT_LEAST_HALF:
        mismatches.append(
            f"P38 trees >= 0.5 is {reproduction['p38_trees_at_least_half']}, expected {EXPECTED_P38_TREES_AT_LEAST_HALF}"
        )
    counts = reproduction["p110_counts"]
    for key, expected in EXPECTED_P110_PASS_COUNTS.items():
        if counts[key] != expected:
            mismatches.append(f"P110 PASS count {key} is {counts[key]}, expected {expected}")
    expected_llr = float(np.log((5.0 / 6.0) / (20.0 / 51.0)))
    if abs(reproduction["p110_llr"] - expected_llr) > NB_TOLERANCE:
        mismatches.append(f"P110 LLR {reproduction['p110_llr']:.10f} != {expected_llr:.10f}")
    expected_updated = float(sigmoid(logit(np.asarray([EXPECTED_PROBABILITY[110]])) + expected_llr)[0])
    if abs(reproduction["p110_updated_probability"] - expected_updated) > NB_TOLERANCE:
        mismatches.append(
            f"P110 updated probability {reproduction['p110_updated_probability']:.10f} != {expected_updated:.10f}"
        )
    if mismatches:
        raise RuntimeError("Phase 12 reproduction failed:\n" + "\n".join(mismatches))


def _rf_pattern_block(tree_rows, paths, summaries, probabilities, ranks, count, rate) -> dict:
    block = {}
    for pattern_id in FOCUS_PATTERNS:
        key = f"P{pattern_id}"
        block[key] = {
            "probability": float(probabilities[pattern_id - 1]),
            "rank": int(ranks[pattern_id - 1]),
            "historical_count": float(count[pattern_id - 1]),
            "historical_rate": float(rate[pattern_id - 1]),
            "summary": {name: value for name, value in summaries[str(pattern_id)].items() if name != "tree_probabilities"},
            "tree_predictions": [row for row in tree_rows if row["pattern_id"] == pattern_id],
            "tree_paths": paths[str(pattern_id)],
        }
    return block


def _shap(pipeline, imputed, names, raw) -> dict:
    try:
        import shap
    except ImportError:
        return {"available": False, "reason": "SHAP is not installed."}
    try:
        explainer = shap.TreeExplainer(pipeline.named_steps["clf"])
        slots = [pattern_id - 1 for pattern_id in FOCUS_PATTERNS]
        array = _shap_array(explainer.shap_values(imputed[slots]))
    except Exception as exc:
        return {"available": False, "reason": f"{type(exc).__name__}: {exc}"}
    patterns = []
    for row_index, pattern_id in enumerate(FOCUS_PATTERNS):
        contributions = []
        for feature_index, name in enumerate(names):
            value = float(array[row_index, feature_index])
            contributions.append(
                {
                    "feature": name,
                    "feature_value": float(raw[pattern_id - 1, feature_index]),
                    "shap_contribution": value,
                }
            )
        contributions.sort(key=lambda item: (-abs(item["shap_contribution"]), item["feature"]))
        patterns.append({"pattern_id": pattern_id, "top": contributions[:8]})
    return {
        "available": True,
        "wording": "A SHAP contribution is the model's local credit for one feature on one row. It is not a physical cause.",
        "patterns": patterns,
    }


def _shap_array(values) -> np.ndarray:
    if isinstance(values, list):
        array = np.asarray(values[-1], dtype=np.float64)
    else:
        array = np.asarray(values, dtype=np.float64)
    if array.ndim == 3:
        array = array[:, :, -1]
    return array


def _path_csv_rows(paths: dict[str, list[dict]]) -> list[dict]:
    rows = []
    for pattern_paths in paths.values():
        for path in pattern_paths:
            for step in path["steps"]:
                rows.append(
                    {
                        "tree_index": path["tree_index"],
                        "pattern_id": path["pattern_id"],
                        "step": step["step"],
                        "feature": step["feature"],
                        "feature_value": step["feature_value"],
                        "threshold": step["threshold"],
                        "direction": step["direction"],
                        "node_id": step["node_id"],
                    }
                )
    return rows


def _markdown(results: dict) -> str:
    p38 = _focus(results, 38)
    p45 = _focus(results, 45)
    p110 = _focus(results, 110)
    p100 = _focus(results, 100)
    worked = results["worked_observation"]
    first = results["recommendation_sequence"][0]
    lines = [
        "# Phase 12 end-to-end decision trace",
        "",
        "This is a walkthrough of one real recommendation for `LOT_1/DIE_04`. Every probability, threshold, and count below was calculated from the live Random Forest fit and the live Naive Bayes tables. It does not change the production policy. The dashboard default remains `ml_adaptive`.",
        "",
        "A feature is a number the model is allowed to look at. A probability is a score between 0 and 1. A prior is the belief before the current die has been tested. A node is one question in a tree. A split is that question's cutoff. A leaf is the end of the questions, where the tree states its probability.",
        "",
        "## 1. Problem statement",
        "",
        "We have 200 scan patterns available for a new die. The objective is to decide which pattern should be executed next. Historical dies are used to create an initial prediction. After patterns are executed on the current die, their PASS/FAIL results are used as evidence to update the ranking.",
        "",
        "Random Forest produces the initial belief. Naive Bayes updates that belief using observations from the current die. The adaptive agent chooses the next unexecuted pattern with the highest updated rank.",
        "",
        "The forest answers: given historical numbers for this pattern, how likely is the structured-failure class? Naive Bayes answers: given the PASS or FAIL we just saw, should that belief move up or down?",
        "",
        "## 2. Input data for LOT_1/DIE_04",
        "",
        f"Target lot: `{results['lot_id']}`. Target die: `{results['die_id']}`.",
        "",
        f"Historical dies: {results['n_history_dies']}. Candidate patterns: {results['n_patterns']}. Features: {results['n_features']}. Training rows: {results['n_training_rows']}, because each of the 53 history dies contributes one row per pattern.",
        "",
        "The target column is `structured_pattern_failure`. A value of 1 means that history die has a structured failure on that pattern. A value of 0 means it does not. This is not the same thing as the compare result. The compare result is PASS when `fail_records` is 0 and FAIL when `fail_records` is greater than 0.",
        "",
        "Leave-one-die-out means the target die is removed before the features, the forest, and the Naive Bayes tables are built. The other dies in LOT_1 may remain in the history. That is the same boundary the ML Adaptive recommender uses for one catalog die.",
        "",
        "The target die's hidden structured-failure labels are not used to train or score the recommendation. They are not a feature, not a training target for this die's rows, and not an input to `recommend_next`. This fit stores 53 history rows in the relationship tables. The saved file `models/phase3/model_config.json` describes an older logistic-regression configuration. The live recommender does not load a saved forest. It refits `forest_pipeline` on the history for the die being scored. This trace does the same refit.",
        "",
        f"The held-out die has {results['holdout_positive_patterns']} structured-failure patterns in the catalog. That count is reported only so a reader can see the label exists. It was not passed to the forest or the agent.",
        "",
        "## 3. Random Forest features",
        "",
        "These are the 30 names the imputer and the forest receive, in model order.",
        "",
        _feature_catalog(results),
        "",
        "A median imputer fills a missing number with the training median. For P38, P45, P110, and P100, the imputed row matches the raw feature row, so the values in the next table are the values the trees compare with their thresholds.",
        "",
        "## 4. Feature values for the example patterns",
        "",
        _feature_table(results),
        "",
        (
            f"P38's historical count is {p38['historical_count']:.0f} out of 53, rate {p38['historical_rate']:.6f}. "
            f"P45's count is {p45['historical_count']:.0f}, rate {p45['historical_rate']:.6f}. "
            f"P110's count is {p110['historical_count']:.0f}, rate {p110['historical_rate']:.6f}. "
            f"P100's count is {p100['historical_count']:.0f}, rate {p100['historical_rate']:.6f}."
        ),
        "",
        "## 5. How one decision tree works",
        "",
        "The forest has 100 trees. Each tree asks a sequence of yes/no questions. Sklearn sends the row left when the feature value is less than or equal to the threshold, and right when it is greater. The leaf probability is the tree's class-1 score. Because the forest uses `class_weight=balanced_subsample`, the class totals stored in a leaf are weighted training-row weights, not a count of dies. `n_node_samples` is the unweighted number of training rows that reached that leaf.",
        "",
        "The trees below are the actual indexes with the highest, middle, and lowest class-1 probability for P38, plus the highest and lowest for P100. Middle means the tree closest to the median of the 100 P38 probabilities.",
        "",
        _selected_tree_sections(results),
        "",
        "## 6. All 100 tree predictions",
        "",
        "Each tree's class-1 probability is in `reports/phase12_tree_predictions.csv`. The forest probability is the arithmetic mean of those 100 numbers.",
        "",
        _tree_summary_table(results),
        "",
        _tree_probability_grid(results, 38),
        "",
        _tree_probability_grid(results, 100),
        "",
        "## 7. How the forest produces the final score",
        "",
        "WHAT THE SYSTEM KNOWS",
        "",
        "One hundred trees each score P38. No current-die PASS/FAIL has been seen.",
        "",
        "CALCULATION",
        "",
        _mean_equation(results, 38),
        "",
        _mean_equation(results, 100),
        "",
        "RESULT",
        "",
        (
            f"P38 = {_fmt(p38['rf_probability'], 10)}, rank {p38['rank']}. "
            f"P100 = {_fmt(p100['rf_probability'], 10)}, rank {p100['rank']}."
        ),
        "",
        "WHAT IT MEANS",
        "",
        "The published score is not a vote count by itself. It is the average of the 100 leaf probabilities. A tree at 0.9 pulls the average up. A tree at 0.0 pulls it down. P38's average stays above one half because "
        f"{results['trees']['38']['count_at_least_half']} of the 100 trees are at least 0.5. "
        f"P100 has {results['trees']['100']['count_at_least_half']} trees at least 0.5.",
        "",
        "## 8. Why P38 ranks above P100",
        "",
        (
            f"P38 has historical count {p38['historical_count']:.0f} and rate {p38['historical_rate']:.6f} "
            f"({p38['historical_count']:.0f}/53). Its forest probability is {_fmt(p38['rf_probability'], 10)} and its rank is {p38['rank']}."
        ),
        "",
        (
            f"P100 has historical count {p100['historical_count']:.0f} and rate {p100['historical_rate']:.6f} "
            f"({p100['historical_count']:.0f}/53). Its forest probability is {_fmt(p100['rf_probability'], 10)} and its rank is {p100['rank']}."
        ),
        "",
        "P100 failed more often in the history. A sorter that only used failure frequency would place P100 ahead of P38. This forest does not do that. The extra features, especially same-lot history, severity, lot count, and the vector indicators, change the leaf the row lands in. Frequency is still used. It is just not used as a monotone rule that more failures always mean a higher score.",
        "",
        _shap_section(results),
        "",
        "Feature importance, in the next section, says which columns the forest uses often. The local SHAP numbers say how this particular row was pushed up or down. Neither one is a physical cause.",
        "",
        "## 9. Feature importance",
        "",
        "Importance is the forest's own Gini importance: how often and how strongly a feature is used to separate training rows. A large number means the trees ask about that feature a lot. It does not mean changing that feature in the lab would change a die.",
        "",
        _importance_table(results),
        "",
        "The full 30-row table is `reports/phase12_feature_importance.csv`.",
        "",
        f"Strongest single feature: `{results['importance']['rows'][0]['feature']}` at {_fmt(results['importance']['rows'][0]['importance'], 6)}.",
        "",
        "These group totals are calculated from this fit. The lot group here is `historical_structured_lot_count` plus the two same-lot columns, which is the grouping used when those three were previously discussed together. Same-lot alone and lot-count alone are also listed so they are not hidden inside the total.",
        "",
        "## 10. Initial recommendation",
        "",
        "At this point no current-die observation has been used. The ranking is the static prior. Rank 1 is the pattern the agent executes first. Ties break toward the smaller pattern id.",
        "",
        _initial_table(results),
        "",
        f"The first recommendation is P{results['initial_ranking'][0]['pattern_id']}.",
        "",
        "## 11. Execute the first pattern",
        "",
        (
            f"The agent recommends P{first['executed_pattern']}. "
            f"The die's stored compare channel for P38 is {results['stored_p38_compare']} "
            f"(`fail_records == 0` is PASS, and `fail_records > 0` is FAIL)."
        ),
        "",
        _observation_wording(results),
        "",
        "The structured label of P38 on this die is not read. The agent receives only the PASS string.",
        "",
        "## 12. Naive Bayes explained",
        "",
        "Naive Bayes asks whether the observation we just saw is more common on historical dies where candidate pattern X was a structured failure, or on historical dies where it was not.",
        "",
        "The prior is the Random Forest probability, the belief before this observation. The likelihood is how common the observation is under one hypothesis. The likelihood ratio is the structured likelihood divided by the not-structured likelihood. A ratio above 1 favors the structured hypothesis. The log-likelihood ratio is the natural log of that ratio, written LLR. Positive LLR moves the candidate up. Negative LLR moves it down. The posterior is the updated belief. In this code the posterior probability is the sigmoid of `logit(prior) + LLR`.",
        "",
        "Log-odds are the logit of a probability: `log(p / (1 - p))`. The sigmoid turns log-odds back into a probability: `1 / (1 + exp(-x))`. Adding evidence in log-odds keeps a strong observation from flattening every score into the same 0.999 number before the ranking is decided. The engine ranks on the log-odds after the first observation and displays the sigmoid.",
        "",
        "Laplace smoothing adds 1 to each side of a count so a zero count does not produce a probability of 0 or 1. With smoothing strength 1, a count of `k` out of `n` becomes `(k + 1) / (n + 2)`.",
        "",
        "## 13. Exact P110 calculation",
        "",
        "WHAT THE SYSTEM KNOWS",
        "",
        (
            f"P110 Random Forest prior = {_fmt(worked['prior_probability'], 10)}. "
            f"History says P110 is a structured failure on {worked['structured_dies']} dies and not on {worked['not_structured_dies']} dies. "
            f"The new observation is P38 = PASS. Among the {worked['structured_dies']} structured dies, P38 was PASS on {worked['pass_among_structured']}. "
            f"Among the {worked['not_structured_dies']} other dies, P38 was PASS on {worked['pass_among_not_structured']}."
        ),
        "",
        "CALCULATION",
        "",
        (
            f"P(P38 PASS | P110 structured) = ({worked['pass_among_structured']} + 1) / ({worked['structured_dies']} + 2) "
            f"= {_fmt(worked['p_observation_given_structured'], 10)}"
        ),
        "",
        (
            f"P(P38 PASS | P110 not structured) = ({worked['pass_among_not_structured']} + 1) / ({worked['not_structured_dies']} + 2) "
            f"= {_fmt(worked['p_observation_given_not_structured'], 10)}"
        ),
        "",
        f"Likelihood ratio = {_fmt(worked['p_observation_given_structured'], 10)} / {_fmt(worked['p_observation_given_not_structured'], 10)} = {_fmt(worked['likelihood_ratio'], 10)}",
        "",
        f"Log likelihood ratio = ln({_fmt(worked['likelihood_ratio'], 10)}) = {_fmt(worked['table_log_likelihood_ratio'], 10)}",
        "",
        f"The relationship table stores the same LLR, {_fmt(worked['table_log_likelihood_ratio'], 10)}. The manual ratio and the table match.",
        "",
        f"Prior log-odds = logit({_fmt(worked['prior_probability'], 10)}) = {_fmt(worked['prior_log_odds'], 10)}",
        "",
        (
            f"Updated log-odds = {_fmt(worked['prior_log_odds'], 10)} + {_fmt(worked['table_log_likelihood_ratio'], 10)} "
            f"= {_fmt(worked['updated_log_odds'], 10)}"
        ),
        "",
        f"Updated probability = sigmoid({_fmt(worked['updated_log_odds'], 10)}) = {_fmt(worked['updated_probability'], 10)}",
        "",
        "RESULT",
        "",
        f"P110 moves from {_fmt(worked['prior_probability'], 10)} to {_fmt(worked['updated_probability'], 10)}.",
        "",
        "WHAT IT MEANS",
        "",
        "On the history, a PASS on P38 showed up on every die where P110 was a structured failure, and less often on dies where P110 was not. The likelihood ratio is about 2.125, so this one PASS is evidence for P110, not against it. The forest is not refit. Only this evidence term is added.",
        "",
        "## 14. Before and after",
        "",
        "Rank before is the static forest rank. Rank after removal is where the pattern would sit if P38 were deleted and nothing else changed. Rank after is the agent's rank among patterns that are still unexecuted, after the Naive Bayes update. A smaller rank is closer to being executed next.",
        "",
        _before_after_table(first),
        "",
        _movement_prose(first),
        "",
        "## 15. Why the ranking changes",
        "",
        "The Random Forest does not change. The historical model does not retrain. The update is:",
        "",
        "RF prior log-odds + observed LLR = updated log-odds.",
        "",
        "Positive LLR moves a candidate up relative to patterns whose LLR is smaller. Negative LLR moves it down. An LLR near zero barely moves it. Removing P38 also shifts later ranks by one even when the LLR is zero, which is why the table separates removal from the evidence update.",
        "",
        f"After this PASS, the highest remaining pattern is P{first['next_recommendation']}. Its displayed score is {_fmt(first['new_score'], 10)}. "
        + (
            "The new order is different from simply deleting P38 from the old list."
            if first["ranking_changed_beyond_removal"]
            else "The new order matches the old list with P38 deleted."
        ),
        "",
        "## 16. Several observations",
        "",
        _sequence_intro(results),
        "",
        _sequence_table(results),
        "",
        "Each row's previous score is the displayed score of the pattern being executed, before it is observed. The new score is the displayed score of the next recommendation after the update. The LLR column is the evidence that observation contributes to the next pattern, not the sum of every observation so far.",
        "",
        "## 17. The whole system",
        "",
        "```text",
        "Historical data",
        "      |",
        "Feature engineering",
        "      |",
        "Random Forest",
        "      |",
        "Initial probability",
        "      |",
        "Initial ranking",
        "      |",
        "Execute recommended pattern",
        "      |",
        "Observe PASS/FAIL",
        "      |",
        "Naive Bayes",
        "      |",
        "Likelihood ratio",
        "      |",
        "Updated log-odds",
        "      |",
        "Updated probability",
        "      |",
        "New ranking",
        "      |",
        "Next pattern",
        "```",
        "",
        "Historical data is the other 53 dies. Feature engineering turns their structured labels, fail records, lot ids, and vector masks into 30 numbers per pattern, without the target die. The Random Forest turns those 30 numbers into one probability per pattern by averaging 100 trees. That probability is the initial ranking. The agent executes the top pattern. The PASS/FAIL result is the only new information. Naive Bayes converts it into a likelihood ratio against every remaining pattern. Adding that ratio to the prior log-odds produces the updated probability. The new ranking picks the next pattern.",
        "",
        "## 18. What the Random Forest does",
        "",
        "Random Forest answers: based on historical features, how likely is this pattern to belong to the structured-failure class?",
        "",
        "It does not read the future result of the target die. It does not retrain after an observation. It does not simply sort by historical failure count. It does not prove a physical cause. A high probability does not guarantee that the pattern will fail on this die.",
        "",
        "## 19. What Naive Bayes does",
        "",
        "Naive Bayes answers: given what we have already observed on this current die, how should we update our belief about the remaining patterns?",
        "",
        "It does not see future results. It does not know the hidden ground truth of unexecuted patterns. It does not retrain the Random Forest. It does not prove a physical cause. It does not replace the Random Forest. The forest probability remains the prior.",
        "",
        "## 20. What the agent does",
        "",
        "Random Forest supplies the initial belief. Naive Bayes supplies the evidence update. The adaptive engine selects the highest-ranked pattern that has not been executed. The observation becomes the next piece of evidence. Then the engine ranks again.",
        "",
        f"On this trace, that loop starts at P{first['executed_pattern']} and, after the PASS, continues at P{first['next_recommendation']}.",
        "",
        "## 21. Limitations",
        "",
        "1. The Random Forest probability is not the historical failure frequency. P38's rate is about 0.057 and its forest probability is about 0.574.",
        "2. Feature importance is not causality. It only says the trees used a column to separate training rows.",
        "3. The physical meaning of the 23 vector indicators has not been established. Each `hist_vector_k` is 1 when log-vector id k appears on a historical structured hit. That is a bit in the stored mask, not a demonstrated scan-chain effect.",
        "4. `pattern_id` can carry synthetic sequence artifacts. The trees are allowed to split on the pattern number itself.",
        "5. Naive Bayes associations are historical correlations. A PASS on one pattern being common beside another pattern's structured label is not a physical mechanism.",
        "6. The current Naive Bayes implementation reduces an observed pattern to PASS when `fail_records == 0` and FAIL when `fail_records > 0`.",
        "7. The conditional probabilities are estimated from historical dies only. This die is not one of those 53.",
        "8. Laplace smoothing is used, with one pseudo-count on each side.",
        "9. The hidden structured target of the current die is not given to the recommender.",
        "10. The system is an advisory ranking system. It is not a guarantee that the next pattern will fail.",
        "",
        "## 22. What the recommendation is",
        "",
        "The system does not make one prediction and stop. It performs sequential decision-making.",
        "",
        f"Initial forest ranking: execute P{results['initial_ranking'][0]['pattern_id']}.",
        "",
        f"After the first observation, P{first['executed_pattern']} = {first['observed_result']}: execute P{first['next_recommendation']}. The score is the forest prior plus this one likelihood ratio.",
        "",
        _later_steps_prose(results),
        "",
        "The pattern recommended next is the highest-ranked unexecuted candidate after the evidence observed so far. On this walkthrough, P38 is first because its average tree probability is the highest of the 200 patterns. P"
        f"{first['next_recommendation']} is next because, after P38 PASS is added in log-odds, it is the top remaining pattern.",
        "",
    ]
    return "\n".join(lines)


def _sequence_intro(results: dict) -> str:
    rows = results["recommendation_sequence"]
    observed = ", ".join(f"P{row['executed_pattern']}={row['observed_result']}" for row in rows)
    if results["stored_p38_compare"] == "PASS" and all(row["observed_result"] == "PASS" for row in rows):
        return (
            "Every result in this table is the die's stored compare channel, read only after the agent selects that pattern. "
            f"The five observations are {observed}. "
            "Each of those patterns has `fail_records` of 0 on LOT_1/DIE_04, so the channel returns PASS. "
            "This is not a demonstration that replaces FAIL with PASS. Hidden structured labels are not read."
        )
    return (
        "Step 1 records the worked PASS on P38. Each later result is the stored compare channel of the pattern just selected: "
        "FAIL when `fail_records` is greater than 0, and PASS when it is 0. Hidden structured labels are not read. "
        f"The observations are {observed}."
    )


def _observation_wording(results: dict) -> str:
    stored = results["stored_p38_compare"]
    if stored == "PASS":
        return (
            "The stored compare channel for P38 is already PASS, so the worked observation is the die's own compare result. "
            "It is still applied only after the pattern is selected."
        )
    return (
        "Illustrative observation — not an evaluation result. "
        f"The stored compare channel for P38 is {stored}, not PASS. "
        "The worked update uses PASS because that is the observation whose historical counts this trace is checking: "
        "4 passes out of 4 structured P110 dies, and 19 passes out of 49 other dies. "
        "Those counts are real history counts. The choice to feed PASS into the agent, rather than the stored "
        f"{stored}, is the demonstration. It is not a Phase 7 benchmark score."
    )


def _feature_catalog(results: dict) -> str:
    groups = results["feature_groups"]
    blocks = [
        ("A. Pattern identity", groups["pattern_identity"]),
        ("B. Historical frequency", groups["frequency"]),
        ("C. Historical lot information", groups["historical_lot"]),
        ("D. Severity", groups["severity"]),
        ("E. Vector indicators", groups["vector"]),
        ("F. Same-lot historical features", groups["same_lot"]),
    ]
    lines = []
    for title, names in blocks:
        lines.append(title)
        lines.append("")
        for name in names:
            text = FEATURE_TEXT.get(name)
            if text is None and name.startswith("hist_vector_"):
                vector_id = name.split("_")[-1]
                text = f"1 if log-vector id {vector_id} appears on any historical structured hit for this pattern, otherwise 0."
            lines.append(f"- `{name}`: {text}")
        lines.append("")
    return "\n".join(lines).rstrip()


def _feature_table(results: dict) -> str:
    names = results["feature_names"]
    by_pattern = {row["pattern_id"]: row["features"] for row in results["focus_features"]}
    header = "| Feature | P38 | P45 | P110 | P100 |"
    bar = "| --- | ---: | ---: | ---: | ---: |"
    lines = [header, bar]
    for name in names:
        cells = [_cell(by_pattern[pattern_id][name], name) for pattern_id in FOCUS_PATTERNS]
        lines.append("| " + " | ".join([f"`{name}`", *cells]) + " |")
    return "\n".join(lines)


def _cell(value: float, name: str) -> str:
    if name == "pattern_id" or name.endswith("_count") or name.startswith("hist_vector_"):
        if abs(value - round(value)) < 1e-9:
            return str(int(round(value)))
    return f"{value:.6f}"


def _selected_tree_sections(results: dict) -> str:
    labels = (
        ("p38_support", 38, "highest class-1 probability for P38"),
        ("p38_middle", 38, "closest to the median class-1 probability for P38"),
        ("p38_reject", 38, "lowest class-1 probability for P38"),
        ("p100_support", 100, "highest class-1 probability for P100"),
        ("p100_reject", 100, "lowest class-1 probability for P100"),
    )
    blocks = []
    for key, pattern_id, why in labels:
        tree_index = results["selected_trees"][key]
        path = next(
            item
            for item in results["rf"]["patterns"][f"P{pattern_id}"]["tree_paths"]
            if item["tree_index"] == tree_index
        )
        probability = results["trees"][str(pattern_id)]["tree_probabilities"][tree_index]
        blocks.append(_one_tree(tree_index, pattern_id, why, path, probability))
    return "\n\n".join(blocks)


def _one_tree(tree_index: int, pattern_id: int, why: str, path: dict, probability: float) -> str:
    lines = [
        f"### Tree {tree_index}",
        "",
        f"Pattern P{pattern_id}. This is the tree with the {why}. Its class-1 probability is {_fmt(probability, 6)}.",
        "",
        "Start",
    ]
    for step in path["steps"]:
        side = "LEFT" if step["direction"] == "left" else "RIGHT"
        lines.extend(
            [
                "",
                f"Feature: `{step['feature']}`",
                "",
                f"Actual P{pattern_id} value: {_fmt(step['feature_value'], 6)}",
                "",
                f"Tree threshold: {_fmt(step['threshold'], 6)}",
                "",
                f"Decision: {side} (node {step['node_id']})",
                "",
                "↓",
            ]
        )
    leaf = path["leaf"]
    lines.extend(
        [
            "",
            f"Leaf node {leaf['leaf_node_id']}",
            "",
            f"Weighted class 0 = {_fmt(leaf['weighted_class_0'], 6)}",
            "",
            f"Weighted class 1 = {_fmt(leaf['weighted_class_1'], 6)}",
            "",
            f"Unweighted training rows in the leaf = {leaf['n_node_samples']}",
            "",
            f"Leaf probability = {_fmt(leaf['class_1_probability'], 6)}",
        ]
    )
    return "\n".join(lines)


def _tree_summary_table(results: dict) -> str:
    lines = [
        "| Pattern | Mean | Min | Median | Max | Std | Trees >= 0.5 | Forest probability |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for pattern_id in FOCUS_PATTERNS:
        row = results["trees"][str(pattern_id)]
        lines.append(
            "| "
            + " | ".join(
                [
                    f"P{pattern_id}",
                    _fmt(row["mean"], 6),
                    _fmt(row["min"], 6),
                    _fmt(row["median"], 6),
                    _fmt(row["max"], 6),
                    _fmt(row["std"], 6),
                    f"{row['count_at_least_half']} / 100",
                    _fmt(row["rf_probability"], 10),
                ]
            )
            + " |"
        )
    return "\n".join(lines)


def _tree_probability_grid(results: dict, pattern_id: int) -> str:
    values = results["trees"][str(pattern_id)]["tree_probabilities"]
    lines = [f"P{pattern_id} class-1 probability by tree index:", "", "| Tree | " + " | ".join(str(index) for index in range(10)) + " |", "| --- | " + " | ".join("---:" for _ in range(10)) + " |"]
    for start in range(0, 100, 10):
        cells = [_fmt(values[index], 4) for index in range(start, start + 10)]
        lines.append(f"| {start}–{start + 9} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _mean_equation(results: dict, pattern_id: int) -> str:
    row = results["trees"][str(pattern_id)]
    return (
        f"P{pattern_id} forest probability = (tree 0 + tree 1 + ... + tree 99) / 100 "
        f"= {_fmt(row['tree_probability_sum'], 10)} / 100 = {_fmt(row['mean'], 10)}. "
        f"The forest's own `predict_proba` is {_fmt(row['rf_probability'], 10)}. "
        f"The difference is {_fmt(row['mean_minus_forest'], 12)}."
    )


def _shap_section(results: dict) -> str:
    shap = results["shap"]
    if not shap.get("available"):
        return f"SHAP was not recomputed in this trace ({shap.get('reason', 'unavailable')}). The path and importance numbers above still come from this fit."
    lines = [
        "SHAP was recomputed on this fit for the four focus patterns. A positive contribution pushes the forest output up for that row. A negative contribution pushes it down. These are not causes.",
        "",
    ]
    for pattern in shap["patterns"]:
        if pattern["pattern_id"] not in (38, 100):
            continue
        bits = [
            f"`{item['feature']}` {_fmt(item['shap_contribution'], 4)}"
            for item in pattern["top"][:5]
        ]
        lines.append(f"Largest absolute contributions for P{pattern['pattern_id']}: " + ", ".join(bits) + ".")
        lines.append("")
    return "\n".join(lines).rstrip()


def _importance_table(results: dict) -> str:
    groups = results["importance"]["groups"]
    lines = [
        "| Group | Importance |",
        "| --- | ---: |",
        f"| Vector indicators | {_fmt(groups['vector'], 6)} |",
        f"| Frequency count + rate | {_fmt(groups['frequency'], 6)} |",
        f"| Lot features (lot count + same-lot count + same-lot rate) | {_fmt(groups['lot'], 6)} |",
        f"| Severity | {_fmt(groups['severity'], 6)} |",
        f"| pattern_id | {_fmt(groups['pattern_identity'], 6)} |",
        f"| Same-lot columns only | {_fmt(results['importance']['same_lot_only'], 6)} |",
        f"| historical_structured_lot_count only | {_fmt(results['importance']['historical_lot_count_only'], 6)} |",
    ]
    return "\n".join(lines)


def _initial_table(results: dict) -> str:
    lines = [
        "| Rank | Pattern | RF probability | Historical count | Historical rate |",
        "| ---: | --- | ---: | ---: | ---: |",
    ]
    for row in results["initial_ranking"]:
        lines.append(
            f"| {row['rank']} | P{row['pattern_id']} | {_fmt(row['rf_probability'], 10)} | "
            f"{row['historical_count']:.0f} | {_fmt(row['historical_rate'], 6)} |"
        )
    return "\n".join(lines)


def _before_after_table(first: dict) -> str:
    wanted = {110, 18, 11, 142, 176}
    rows = [row for row in first["focus"] if row["candidate_pattern"] in wanted]
    rows.sort(key=lambda row: row["rank_before"])
    lines = [
        "| Pattern | Before | NB evidence (LLR) | After | Rank before | Rank after removal only | Rank after |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        lines.append(
            f"| P{row['candidate_pattern']} | {_fmt(row['prior_probability'], 6)} | {_fmt(row['log_likelihood_ratio'], 6)} | "
            f"{_fmt(row['updated_probability'], 6)} | {row['rank_before']} | {row['rank_after_removal_only']} | {row['rank_after']} |"
        )
    return "\n".join(lines)


def _movement_prose(first: dict) -> str:
    rows = [row for row in first["focus"] if row["candidate_pattern"] != first["executed_pattern"] and row["rank_after"] is not None]
    climbed = sorted(rows, key=lambda row: row["rank_after"] - row["rank_after_removal_only"])[:3]
    dropped = sorted(rows, key=lambda row: row["rank_after_removal_only"] - row["rank_after"])[:3]
    up = ", ".join(
        f"P{row['candidate_pattern']} from removal-rank {row['rank_after_removal_only']} to {row['rank_after']}"
        for row in climbed
        if row["rank_after"] < row["rank_after_removal_only"]
    )
    down = ", ".join(
        f"P{row['candidate_pattern']} from removal-rank {row['rank_after_removal_only']} to {row['rank_after']}"
        for row in dropped
        if row["rank_after"] > row["rank_after_removal_only"]
    )
    return (
        "Among the listed patterns, movement beyond deleting P38: "
        f"up: {up or 'none'}. Down: {down or 'none'}."
    )


def _sequence_table(results: dict) -> str:
    lines = [
        "| Step | Executed | Result | Previous score | LLR on next pattern | New score | Next |",
        "| ---: | --- | --- | ---: | ---: | ---: | --- |",
    ]
    for row in results["recommendation_sequence"]:
        lines.append(
            f"| {row['step']} | P{row['executed_pattern']} | {row['observed_result']} | {_fmt(row['previous_score'], 6)} | "
            f"{_fmt(row['nb_llr_on_next'], 6)} | {_fmt(row['new_score'], 6)} | P{row['next_recommendation']} |"
        )
    return "\n".join(lines)


def _later_steps_prose(results: dict) -> str:
    bits = []
    running = []
    for row in results["recommendation_sequence"]:
        running.append(f"P{row['executed_pattern']} {row['observed_result']}")
        if row["step"] == 1:
            continue
        bits.append(
            f"After {', then '.join(running)}: execute P{row['next_recommendation']}."
        )
    return " ".join(bits)


def _focus(results: dict, pattern_id: int) -> dict:
    return next(row for row in results["focus_features"] if row["pattern_id"] == pattern_id)


def _fmt(value, digits: int) -> str:
    return f"{float(value):.{digits}f}"


def _write_csv(path: Path, rows: list[dict], fields: tuple[str, ...]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fields), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fields})


def _jsonable(value):
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, np.ndarray):
        return _jsonable(value.tolist())
    if isinstance(value, np.floating):
        return float(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, float):
        return float(value)
    return value


def _fingerprint(root: Path) -> dict[str, str]:
    paths: list[Path] = []
    for folder in ("data/synthetic", "data/processed", "data/features", "models"):
        base = root / folder
        paths.extend(path for path in iter_unfollowed(base) if path.is_file())
    reports = root / "reports"
    for pattern in (
        "phase5_*",
        "phase7_*",
        "scoring_correction_*",
        "phase9_policy_*",
        "phase10_*",
        "phase11_*",
    ):
        paths.extend(reports.glob(pattern))
    for relative in (
        "docs/PHASE9_API_ARCHITECTURE.md",
        "docs/PHASE9_POLICY_SELECTION.md",
        "docs/PHASE10_END_TO_END_VALIDATION.md",
        "docs/PHASE10_RF_EXPLAINABILITY_AUDIT.md",
        "docs/PHASE11_HYBRID_POLICY_EVALUATION.md",
        "src/recommendation/recommender.py",
        "src/recommendation/adaptive_engine.py",
        "src/recommendation/phase4_engine.py",
        "src/recommendation/phase4_relationships.py",
        "src/recommendation/policies.py",
        "src/recommendation/frequency_policy.py",
        "src/api/dashboard.py",
        "src/api/app.py",
        "src/api/sessions.py",
        "src/api/schemas.py",
    ):
        paths.append(root / relative)
    digest = hash_raw_sidecar(root)
    for path in paths:
        if path.is_file():
            digest[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest
