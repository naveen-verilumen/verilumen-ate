"""Leave-one-die-out evaluation for the offline bandit.

The held-out die is absent from history, forest fitting, normalization, and
reward updates. Training-die forest scores come from a two-way cross-fit so
a die's own structured labels are not in the forest that scores it. The
holdout forest is the existing pipeline fit on the whole training partition.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

import numpy as np

from evaluation.first_structured_failure import patterns_to_first_structured_failure
from ml.phase3_data import N_PATTERNS, Catalog, feature_columns, features_for_patterns
from ml.phase3_eval import (
    capture_curve,
    cumulative_fraction,
    fit_predict,
    forest_pipeline,
    lodo_partitions,
    random_scores,
    ranking_at_k,
    training_matrix,
)
from ml.static_model import RANDOM_SEED
from recommendation.frequency_policy import frequency_sort_order
from recommendation.phase4_engine import rank_patterns
from rl.bandit import FEATURE_NAMES, RIDGE_ALPHA, STATIC_FEATURES, TRAIN_EPSILON, RidgeBandit
from rl.environment import PolicyObservation, ScanEpisode
from rl.reward import PRIMARY_HIT_WEIGHT, PRIMARY_STEP_COST, SENSITIVITY_STEP_COSTS, RewardConfig

CURVE_AREA_DEFINITION = (
    "Mean of the 200 cumulative structured-failure fractions from cumulative_fraction. "
    "Each step's value is the share of that die's structured failures discovered so far. "
    "The mean is a discrete normalized area: larger means earlier discovery. "
    "Dies with no structured failures have no curve and are excluded."
)
PATTERNS_TO_50_DEFINITION = (
    "capture_curve patterns_to_50pct: the 1-based execution step at which "
    "ceil(0.5 * N) distinct structured-failure patterns have been executed. "
    "N is that die's structured-failure count. Dies with N = 0 are excluded."
)
PAIRED_INTERVAL = (
    "Normal approximation: mean ± 1.96 * sample standard deviation / sqrt(n), ddof=1. "
    "With a few dozen dies this interval is approximate. Overlapping separate "
    "policy intervals are not used as a significance test; the paired interval is."
)
ARCHIVED_NOTE = (
    "Previously published RF+NB and frequency+NB averages are not recomputed and "
    "are not paired with these orders. The archived RF+NB patterns-to-50% figure "
    "recorded in scoring_correction is 53.89."
)

ROBUSTNESS_SEEDS = (RANDOM_SEED, RANDOM_SEED + 1, RANDOM_SEED + 2)
POLICY_NAMES = (
    "rl",
    "random_forest_static",
    "random",
    "sequential",
    "historical_frequency_static",
)
LOWER_IS_BETTER = {"patterns_to_50pct", "patterns_to_first", "mean_rank_of_positives"}
PAIRED_METRICS = (
    "patterns_to_50pct",
    "patterns_to_first",
    "precision_at_10",
    "recall_at_10",
    "curve_area",
    "mean_rank_of_positives",
)


@dataclass(frozen=True)
class ExperimentConfig:
    seed: int
    hit_weight: float = PRIMARY_HIT_WEIGHT
    step_cost: float = PRIMARY_STEP_COST

    @property
    def key(self) -> str:
        return f"cost_{self.step_cost:.2f}_seed_{self.seed}"

    @property
    def reward(self) -> RewardConfig:
        return RewardConfig(self.hit_weight, self.step_cost)


PRIMARY_CONFIG = ExperimentConfig(RANDOM_SEED, PRIMARY_HIT_WEIGHT, PRIMARY_STEP_COST)
EXPERIMENT_CONFIGS = tuple(
    ExperimentConfig(seed, PRIMARY_HIT_WEIGHT, cost)
    for seed in ROBUSTNESS_SEEDS
    for cost in SENSITIVITY_STEP_COSTS
)


def cross_fit_groups(train_indices: list[int]) -> tuple[tuple[list[int], list[int]], tuple[list[int], list[int]]]:
    """Two groups. Each die is scored by the forest fit on the other group."""
    ordered = sorted(int(index) for index in train_indices)
    if len(ordered) < 2:
        raise ValueError("cross-fit needs at least two training dies")
    mid = len(ordered) // 2
    left, right = ordered[:mid], ordered[mid:]
    if len(left) < 2 or len(right) < 2:
        raise ValueError("each cross-fit forest needs two dies so each training row can exclude itself")
    return (left, right), (right, left)


def assert_fold_isolated(holdout: int, history: list[int]) -> None:
    if holdout in history:
        raise AssertionError("held-out die is inside its training history")
    if len(set(history)) != len(history):
        raise AssertionError("training history repeats a die")


def _finite_median(column: np.ndarray) -> float:
    finite = column[np.isfinite(column)]
    if finite.size == 0:
        return 0.0
    return float(np.median(finite))


def static_norm(rows: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Median, mean, and scale of static features. Zero scales become 1."""
    matrix = np.asarray(rows, dtype=np.float64)
    if matrix.ndim != 2 or matrix.shape[1] != STATIC_FEATURES or matrix.shape[0] < 1:
        raise ValueError("norm rows must be static feature vectors")
    median = np.array([_finite_median(matrix[:, column]) for column in range(matrix.shape[1])], dtype=np.float64)
    filled = np.where(np.isfinite(matrix), matrix, median)
    mean = filled.mean(axis=0)
    std = filled.std(axis=0)
    std = np.where(std > 0, std, 1.0)
    return median, mean, std


def historical_columns(features: np.ndarray) -> dict[str, np.ndarray]:
    names = {name: index for index, name in enumerate(feature_columns(True))}
    return {
        "historical_count": features[:, names["historical_structured_failure_count"]].astype(np.float64),
        "historical_rate": features[:, names["historical_structured_failure_rate"]].astype(np.float64),
        "same_lot_count": features[:, names["same_lot_historical_structured_failure_count"]].astype(np.float64),
        "same_lot_rate": features[:, names["same_lot_historical_structured_failure_rate"]].astype(np.float64),
    }


def _predict_scores(pipeline, features: np.ndarray) -> np.ndarray:
    classes = [int(label) for label in pipeline.named_steps["clf"].classes_]
    if 1 not in classes:
        return np.zeros(features.shape[0], dtype=np.float64)
    from ml.phase3_eval import positive_probabilities

    return positive_probabilities(pipeline, features)


def cross_fit_scores(catalog: Catalog, train_indices: list[int]) -> dict[int, np.ndarray]:
    """One score vector per training die, from a forest that did not see that die's labels."""
    scores: dict[int, np.ndarray] = {}
    ordered = sorted(train_indices)
    for fit_on, score_for in cross_fit_groups(ordered):
        if any(die in fit_on for die in score_for):
            raise AssertionError("a die is scored by a forest that includes it")
        train_x, train_y = training_matrix(catalog, fit_on, True)
        pipeline = forest_pipeline()
        pipeline.fit(train_x, np.asarray(train_y).astype(int))
        for die in score_for:
            history = [index for index in ordered if index != die]
            assert_fold_isolated(die, history)
            features = features_for_patterns(catalog, die, history, True)
            scores[die] = _predict_scores(pipeline, features)
    if set(scores) != set(ordered):
        raise AssertionError("cross-fit did not score every training die")
    return scores


def holdout_forest(catalog: Catalog, holdout: int, history: list[int]) -> tuple[np.ndarray, np.ndarray]:
    """Existing forest fit on the training partition, then the holdout feature row."""
    assert_fold_isolated(holdout, history)
    features = features_for_patterns(catalog, holdout, history, True)
    train_x, train_y = training_matrix(catalog, history, True)
    _pipeline, scores = fit_predict(forest_pipeline(), train_x, train_y, features)
    return features, np.asarray(scores, dtype=np.float64)


def make_episode(catalog: Catalog, die: int, rf_scores: np.ndarray, features: np.ndarray, reward: RewardConfig) -> ScanEpisode:
    columns = historical_columns(features)
    return ScanEpisode(
        compare_fail=np.asarray(catalog.fail_records[die]) > 0,
        structured_labels=catalog.label[die],
        rf_scores=rf_scores,
        historical_count=columns["historical_count"],
        historical_rate=columns["historical_rate"],
        same_lot_count=columns["same_lot_count"],
        same_lot_rate=columns["same_lot_rate"],
        reward=reward,
    )


def static_feature_matrix(catalog: Catalog, die: int, rf_scores: np.ndarray, features: np.ndarray) -> np.ndarray:
    columns = historical_columns(features)
    pattern_ids = np.arange(1, rf_scores.shape[0] + 1, dtype=np.float64)
    return np.column_stack(
        [
            np.asarray(rf_scores, dtype=np.float64),
            columns["historical_count"],
            columns["historical_rate"],
            columns["same_lot_count"],
            columns["same_lot_rate"],
            pattern_ids,
        ]
    )


def train_episode(policy: RidgeBandit, episode: ScanEpisode, rng: np.random.Generator, epsilon: float) -> float:
    """Update on the pre-action context and the post-action reward. Returns the mean reward."""
    rewards = []
    while not episode.done:
        observation = episode.observation()
        if not isinstance(observation, PolicyObservation):
            raise TypeError("training observes a PolicyObservation")
        action = policy.act(observation, episode.legal_actions(), rng, epsilon)
        context = policy.context_for(observation, action)
        result = episode.step(action)
        policy.update(context, result.reward)
        rewards.append(result.reward)
    if len(rewards) != episode.pattern_count:
        raise AssertionError("training episode did not execute every pattern")
    return float(np.mean(rewards))


def rollout(policy: RidgeBandit, episode: ScanEpisode) -> list[int]:
    """Greedy holdout pass. The reward is discarded and the weights stay frozen."""
    if not policy.frozen:
        raise RuntimeError("holdout rollout requires a frozen policy")
    updates = policy.updates
    rng = np.random.default_rng(0)
    order: list[int] = []
    while not episode.done:
        observation = episode.observation()
        action = policy.act(observation, episode.legal_actions(), rng, 0.0)
        episode.step(action)
        order.append(action)
    if policy.updates != updates:
        raise AssertionError("holdout rollout updated the policy")
    if len(order) != episode.pattern_count or len(set(order)) != len(order):
        raise AssertionError("holdout order is not a complete permutation")
    return order


def baseline_orders(die_index: int, rf_scores: np.ndarray, historical_count: np.ndarray, historical_rate: np.ndarray) -> dict[str, list[int]]:
    pattern_ids = list(range(1, int(rf_scores.shape[0]) + 1))
    if len(pattern_ids) != N_PATTERNS:
        raise ValueError("baselines use the catalog pattern count")
    return {
        "random_forest_static": rank_patterns(rf_scores, pattern_ids),
        "random": rank_patterns(random_scores(die_index), pattern_ids),
        "sequential": pattern_ids,
        "historical_frequency_static": frequency_sort_order(historical_count, historical_rate),
    }


def score_order(pattern_order: list[int], structured_labels) -> dict:
    """Score one finished order with the existing metric functions.

    ``capture_curve`` and ``ranking_at_k`` index labels by slot, so pattern ids
    are converted. ``patterns_to_first_structured_failure`` keeps pattern ids.
    """
    labels = np.asarray(structured_labels, dtype=int)
    slots = np.asarray([int(pattern_id) - 1 for pattern_id in pattern_order], dtype=int)
    if slots.shape != labels.shape or set(slots) != set(range(labels.shape[0])):
        raise ValueError("order must be a permutation of the pattern slots")
    capture = capture_curve(slots, labels)
    at_k = ranking_at_k(slots, labels)
    curve = cumulative_fraction(slots, labels)
    positives = int(labels.sum())
    return {
        "positives": positives,
        "discovery_eligible": positives > 0,
        "patterns_to_25pct": capture["patterns_to_25pct"],
        "patterns_to_50pct": capture["patterns_to_50pct"],
        "patterns_to_75pct": capture["patterns_to_75pct"],
        "patterns_to_90pct": capture["patterns_to_90pct"],
        "patterns_to_100pct": capture["patterns_to_100pct"],
        "patterns_to_first": patterns_to_first_structured_failure(pattern_order, labels),
        "precision_at_5": at_k["precision_at_5"],
        "precision_at_10": at_k["precision_at_10"],
        "precision_at_20": at_k["precision_at_20"],
        "recall_at_5": at_k["recall_at_5"],
        "recall_at_10": at_k["recall_at_10"],
        "recall_at_20": at_k["recall_at_20"],
        "mean_rank_of_positives": at_k["mean_rank_of_positives"],
        "curve_area": None if curve is None else float(np.mean(curve)),
    }


def _mean_std(values: list[float]) -> dict:
    if not values:
        return {"n": 0, "mean": None, "std": None}
    array = np.asarray(values, dtype=np.float64)
    std = float(array.std(ddof=1)) if len(array) > 1 else 0.0
    return {"n": int(array.size), "mean": float(array.mean()), "std": std}


def paired_summary(diffs: list[float], lower_is_better: bool) -> dict:
    stats = _mean_std(diffs)
    interval = None
    if stats["n"] >= 2 and stats["mean"] is not None and stats["std"] is not None:
        half = 1.96 * stats["std"] / math.sqrt(stats["n"])
        interval = [stats["mean"] - half, stats["mean"] + half]
    better = worse = ties = 0
    for diff in diffs:
        if diff == 0:
            ties += 1
        elif lower_is_better and diff < 0:
            better += 1
        elif not lower_is_better and diff > 0:
            better += 1
        else:
            worse += 1
    return {
        "n": stats["n"],
        "mean_rl_minus_rf": stats["mean"],
        "std": stats["std"],
        "ci95_normal": interval,
        "rl_better": better,
        "ties": ties,
        "rf_better": worse,
        "lower_is_better": lower_is_better,
        "interval_method": PAIRED_INTERVAL,
    }


def summarize_policy(rows: list[dict]) -> dict:
    summary = {"dies": len(rows)}
    eligible = [row for row in rows if row["discovery_eligible"]]
    summary["discovery_eligible_dies"] = len(eligible)
    summary["zero_positive_dies_excluded_from_discovery"] = len(rows) - len(eligible)
    for metric in ("precision_at_10", "precision_at_5", "precision_at_20"):
        summary[metric] = _mean_std([float(row[metric]) for row in rows])
    for metric in ("patterns_to_50pct", "patterns_to_first", "recall_at_10", "curve_area", "mean_rank_of_positives"):
        summary[metric] = _mean_std([float(row[metric]) for row in eligible if row[metric] is not None])
    return summary


def compare_with_rf(rows: list[dict]) -> dict:
    compared = {}
    for metric in PAIRED_METRICS:
        eligible = rows
        if metric not in ("precision_at_10",):
            eligible = [row for row in rows if row["rl"]["discovery_eligible"] and row["rl"][metric] is not None]
        diffs = []
        per_die = []
        for row in eligible:
            diff = float(row["rl"][metric]) - float(row["random_forest_static"][metric])
            diffs.append(diff)
            per_die.append({"fold": row["fold"], "die_key": row["die_key"], "diff": diff})
        compared[metric] = paired_summary(diffs, metric in LOWER_IS_BETTER)
        compared[metric]["per_die"] = per_die
    return compared


def production_decision(paired: dict) -> dict:
    """The live policy stays Random Forest. A favorable interval only marks a follow-up."""
    block = paired.get("patterns_to_50pct", {})
    mean = block.get("mean_rl_minus_rf")
    interval = block.get("ci95_normal")
    favorable = mean is not None and interval is not None and mean < 0 and interval[1] < 0
    if favorable:
        reason = (
            "On this run the paired patterns-to-50% interval lies below zero, so the "
            "bandit needed fewer patterns than RF static. That is not a production switch. "
            "The live dashboard stays on the frozen Random Forest ranking pending a separate review."
        )
        status = "follow_up_only"
    else:
        reason = (
            "The primary paired patterns-to-50% result does not show a reliable gain over "
            "RF static. Reject the bandit for production consideration and keep the live "
            "frozen Random Forest ranking."
        )
        status = "reject"
    return {
        "live_policy": "random_forest",
        "replace_live_policy": False,
        "rl_for_production": status,
        "primary_config": PRIMARY_CONFIG.key,
        "reason": reason,
    }


def _fit_policy(
    catalog: Catalog,
    train_indices: list[int],
    prepared: dict[int, tuple[np.ndarray, np.ndarray]],
    norm: tuple[np.ndarray, np.ndarray, np.ndarray],
    config: ExperimentConfig,
) -> tuple[RidgeBandit, list[float]]:
    policy = RidgeBandit(RIDGE_ALPHA)
    policy.set_training_norm(*norm)
    rng = np.random.default_rng(config.seed)
    episode_rewards = []
    for die in sorted(train_indices):
        rf_scores, features = prepared[die]
        episode = make_episode(catalog, die, rf_scores, features, config.reward)
        episode_rewards.append(train_episode(policy, episode, rng, TRAIN_EPSILON))
    policy.freeze()
    return policy, episode_rewards


def evaluate_fold(catalog: Catalog, holdout: int, configs: tuple[ExperimentConfig, ...] = EXPERIMENT_CONFIGS) -> dict:
    started = time.perf_counter()
    history = dict(lodo_partitions(catalog))[holdout]
    assert_fold_isolated(holdout, history)
    for die in history:
        feature_history = [index for index in history if index != die]
        assert_fold_isolated(die, feature_history)
        if holdout in feature_history:
            raise AssertionError("holdout entered a training die's feature history")

    training_scores = cross_fit_scores(catalog, history)
    prepared: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    norm_rows = []
    for die in history:
        feature_history = [index for index in history if index != die]
        features = features_for_patterns(catalog, die, feature_history, True)
        prepared[die] = (training_scores[die], features)
        norm_rows.append(static_feature_matrix(catalog, die, training_scores[die], features))
    norm = static_norm(np.vstack(norm_rows))

    holdout_features, holdout_rf = holdout_forest(catalog, holdout, history)
    rf_seconds = time.perf_counter() - started
    columns = historical_columns(holdout_features)
    baselines = baseline_orders(holdout, holdout_rf, columns["historical_count"], columns["historical_rate"])
    scored_baselines = {
        name: score_order(order, catalog.label[holdout]) for name, order in baselines.items()
    }

    per_config = {}
    primary_diag = None
    train_seconds = 0.0
    inference_seconds = 0.0
    for config in configs:
        train_started = time.perf_counter()
        policy, episode_rewards = _fit_policy(catalog, history, prepared, norm, config)
        train_seconds += time.perf_counter() - train_started
        updates_before = policy.updates
        episode = make_episode(catalog, holdout, holdout_rf, holdout_features, config.reward)
        infer_started = time.perf_counter()
        order = rollout(policy, episode)
        inference_seconds += time.perf_counter() - infer_started
        if policy.updates != updates_before:
            raise AssertionError("holdout reward changed the weight update count")
        record = {
            "order_equals_rf": order == baselines["random_forest_static"],
            "metrics": score_order(order, catalog.label[holdout]),
            "updates": updates_before,
            "holdout_updates": policy.updates - updates_before,
        }
        if config.key == PRIMARY_CONFIG.key:
            record["order"] = order
            record["coefficients"] = {
                name: float(value) for name, value in zip(FEATURE_NAMES, policy.coefficients())
            }
            primary_diag = {
                "coefficients": record["coefficients"],
                "training_episode_mean_rewards": episode_rewards,
                "order_equals_rf": record["order_equals_rf"],
            }
        per_config[config.key] = record
    return {
        "fold": holdout,
        "history_size": len(history),
        "baselines": scored_baselines,
        "baseline_orders": {name: order for name, order in baselines.items() if name == "random_forest_static"},
        "configs": per_config,
        "primary": primary_diag,
        "timing": {
            "rf_seconds": rf_seconds,
            "train_seconds": train_seconds,
            "inference_seconds": inference_seconds,
        },
    }


def _policy_rows(fold_results: list[dict], config_key: str) -> list[dict]:
    rows = []
    for fold in fold_results:
        rl = fold["configs"][config_key]["metrics"]
        paired = {"fold": fold["fold"], "die_key": fold["die_key"], "rl": rl}
        paired.update(fold["baselines"])
        rows.append(paired)
    return rows


def _default_progress(message: str) -> None:
    print(message, flush=True)


def run_lodo(
    catalog: Catalog,
    configs: tuple[ExperimentConfig, ...] = EXPERIMENT_CONFIGS,
    progress=None,
) -> dict:
    if progress is None:
        progress = _default_progress
    if int(catalog.label.shape[1]) != N_PATTERNS:
        raise ValueError("the catalog does not have 200 patterns")
    folds = lodo_partitions(catalog)
    fold_results = []
    started = time.perf_counter()
    for number, (holdout, _history) in enumerate(folds, start=1):
        progress(
            f"rl lodo fold {number}/{len(folds)} holdout {holdout} started "
            f"elapsed_seconds={time.perf_counter() - started:.1f}"
        )
        evaluated = evaluate_fold(catalog, holdout, configs)
        evaluated["lot_directory"] = catalog.lot_directory[holdout]
        evaluated["die_key"] = catalog.die_key[holdout]
        evaluated["die_filename"] = catalog.die_filename[holdout]
        fold_results.append(evaluated)
        progress(
            f"rl lodo fold {number}/{len(folds)} holdout {holdout} completed "
            f"elapsed_seconds={time.perf_counter() - started:.1f}"
        )

    configs_out = {}
    for config in configs:
        rows = _policy_rows(fold_results, config.key)
        policy_summary = {"rl": summarize_policy([row["rl"] for row in rows])}
        for name in POLICY_NAMES:
            if name == "rl":
                continue
            policy_summary[name] = summarize_policy([row[name] for row in rows])
        configs_out[config.key] = {
            "seed": config.seed,
            "hit_weight": config.hit_weight,
            "step_cost": config.step_cost,
            "primary": config.key == PRIMARY_CONFIG.key,
            "policies": policy_summary,
            "paired_vs_random_forest_static": compare_with_rf(rows),
            "dies": [
                {
                    "fold": row["fold"],
                    "die_key": row["die_key"],
                    "lot_directory": next(item["lot_directory"] for item in fold_results if item["fold"] == row["fold"]),
                    "positives": row["rl"]["positives"],
                    "discovery_eligible": row["rl"]["discovery_eligible"],
                    "rl": row["rl"],
                    "random_forest_static": row["random_forest_static"],
                    "random": row["random"],
                    "sequential": row["sequential"],
                    "historical_frequency_static": row["historical_frequency_static"],
                    "rl_order_equals_rf": next(
                        item["configs"][config.key]["order_equals_rf"] for item in fold_results if item["fold"] == row["fold"]
                    ),
                }
                for row in rows
            ],
        }

    primary_folds = [fold["primary"] for fold in fold_results if fold["primary"] is not None]
    coefficients = []
    if primary_folds and primary_folds[0] is not None:
        for name in FEATURE_NAMES:
            values = [fold["coefficients"][name] for fold in primary_folds]
            coefficients.append((name, float(np.mean(values)), float(np.mean(np.abs(values)))))
    equal_orders = sum(1 for fold in primary_folds if fold and fold["order_equals_rf"])
    decision_source = configs_out[PRIMARY_CONFIG.key]["paired_vs_random_forest_static"]
    timing = {
        "rf_seconds": float(sum(fold["timing"]["rf_seconds"] for fold in fold_results)),
        "train_seconds": float(sum(fold["timing"]["train_seconds"] for fold in fold_results)),
        "inference_seconds": float(sum(fold["timing"]["inference_seconds"] for fold in fold_results)),
    }
    return {
        "split": "leave_one_die_out",
        "target": "structured_pattern_failure",
        "observation": "compare PASS/FAIL after execution; structured label is training reward only",
        "algorithm": "ridge contextual bandit",
        "ridge_alpha": RIDGE_ALPHA,
        "train_epsilon": TRAIN_EPSILON,
        "eval_epsilon": 0.0,
        "pattern_count": N_PATTERNS,
        "dies": catalog.n_dies,
        "definitions": {
            "patterns_to_50pct": PATTERNS_TO_50_DEFINITION,
            "curve_area": CURVE_AREA_DEFINITION,
            "paired_interval": PAIRED_INTERVAL,
            "archived_baselines": ARCHIVED_NOTE,
        },
        "primary_config": PRIMARY_CONFIG.key,
        "configs": configs_out,
        "diagnostics": {
            "mean_coefficient": {name: mean for name, mean, _abs in coefficients},
            "mean_absolute_coefficient": {name: magnitude for name, _mean, magnitude in coefficients},
            "primary_dies_whose_order_matches_rf": equal_orders,
            "training_note": (
                "A full episode's total reward does not depend on order, because every pattern "
                "is executed once. Coefficients are the evidence that the linear model used the "
                "context. They are not holdout proof."
            ),
        },
        "decision": production_decision(decision_source),
        "timing": timing,
        "folds": [
            {
                "fold": fold["fold"],
                "die_key": fold["die_key"],
                "lot_directory": fold["lot_directory"],
                "history_size": fold["history_size"],
                "primary_order": fold["configs"][PRIMARY_CONFIG.key].get("order"),
                "rf_order": fold["baseline_orders"]["random_forest_static"],
            }
            for fold in fold_results
        ],
    }


def render_report(results: dict) -> str:
    primary = results["configs"][results["primary_config"]]
    decision = results["decision"]
    lines = [
        "# Offline contextual bandit",
        "",
        "Isolated leave-one-die-out experiment. The live dashboard policy is unchanged.",
        "",
    ]
    if "run" in results:
        lines.append(f"Run {results['run']['run_id']}: {results['run']['status']}.")
        lines.append("")
    lines.append(f"Decision: {decision['rl_for_production']}. {decision['reason']}")
    lines.extend(
        [
        "",
        "## Protocol",
        "",
        results["definitions"]["patterns_to_50pct"],
        "",
        results["definitions"]["curve_area"],
        "",
        results["definitions"]["paired_interval"],
        "",
        results["definitions"]["archived_baselines"],
        "",
        f"Primary config: hit weight 1, step cost 0.01, seed {RANDOM_SEED}, train epsilon {results['train_epsilon']}, eval epsilon 0.",
        "Sensitivity step costs are 0, 0.01, and 0.05. Extra seeds are 43 and 44. None of those cells replaces the primary config.",
        "",
        results["diagnostics"]["training_note"],
        "",
        "## Primary means",
        "",
        "| Policy | Patterns to 50% | Patterns to first | Precision@10 | Recall@10 | Curve area |",
        "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for name in POLICY_NAMES:
        block = primary["policies"][name]
        lines.append(
            "| "
            + " | ".join(
                [
                    name,
                    _fmt(block["patterns_to_50pct"]),
                    _fmt(block["patterns_to_first"]),
                    _fmt(block["precision_at_10"]),
                    _fmt(block["recall_at_10"]),
                    _fmt(block["curve_area"]),
                ]
            )
            + " |"
        )
    eligible = primary["policies"]["rl"]["discovery_eligible_dies"]
    excluded = primary["policies"]["rl"]["zero_positive_dies_excluded_from_discovery"]
    lines.extend(
        [
            "",
            f"Discovery metrics use {eligible} dies with at least one structured failure. {excluded} zero-positive dies are excluded from those metrics and remain in precision.",
            "",
            "## Paired difference, RL minus RF static",
            "",
            "Negative patterns-to-50% and patterns-to-first differences favor RL. Positive precision, recall, and curve-area differences favor RL.",
            "",
        ]
    )
    paired = primary["paired_vs_random_forest_static"]
    for metric in ("patterns_to_50pct", "patterns_to_first", "precision_at_10", "recall_at_10", "curve_area"):
        block = paired[metric]
        lines.append(
            f"- {metric}: mean {block['mean_rl_minus_rf']}, 95% interval {block['ci95_normal']}, "
            f"RL better {block['rl_better']}, ties {block['ties']}, RF better {block['rf_better']}, n {block['n']}."
        )
    lines.extend(["", "## Sensitivity and seeds", ""])
    for key, config in results["configs"].items():
        mark = "primary" if config["primary"] else "not used for selection"
        mean = config["policies"]["rl"]["patterns_to_50pct"]["mean"]
        diff = config["paired_vs_random_forest_static"]["patterns_to_50pct"]["mean_rl_minus_rf"]
        lines.append(f"- {key} ({mark}): RL patterns to 50% {mean}, paired difference {diff}.")
    lines.extend(
        [
            "",
            "## Coefficients",
            "",
            "Mean weight across folds on the standardized context. This is a training diagnostic.",
            "",
        ]
    )
    for name, value in results["diagnostics"]["mean_coefficient"].items():
        lines.append(f"- {name}: {value}")
    lines.extend(
        [
            "",
            f"Primary holdout orders identical to RF static: {results['diagnostics']['primary_dies_whose_order_matches_rf']} of {results['dies']}.",
            "",
            "## Per-die primary patterns to 50%",
            "",
            "| Die | Positives | RL | RF static | Difference |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    for die in primary["dies"]:
        if not die["discovery_eligible"]:
            lines.append(f"| {die['die_key']} | 0 | excluded | excluded |  |")
            continue
        rl_value = die["rl"]["patterns_to_50pct"]
        rf_value = die["random_forest_static"]["patterns_to_50pct"]
        lines.append(f"| {die['lot_directory']} {die['die_key']} | {die['positives']} | {rl_value} | {rf_value} | {rl_value - rf_value} |")
    if "dataset" in results:
        lines.extend(["", "## Dataset", "", results["dataset"]["note"], "", f"Ground truth file: {results['dataset']['ground_truth']}"])
    if "timing" in results:
        timing = results["timing"]
        lines.extend(
            [
                "",
                "## Timing",
                "",
                f"Forest fit seconds: {timing.get('rf_seconds')}.",
                f"Bandit training seconds: {timing.get('train_seconds')}.",
                f"Greedy inference seconds: {timing.get('inference_seconds')}.",
                f"Total seconds: {timing.get('total_seconds')}.",
            ]
        )
    lines.append("")
    return "\n".join(lines)


def _fmt(block: dict) -> str:
    if block["mean"] is None:
        return f"n={block['n']}"
    return f"{block['mean']:.4f} (sd {block['std']:.4f}, n={block['n']})"


def json_ready(value):
    if isinstance(value, dict):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(item) for item in value]
    if isinstance(value, np.ndarray):
        return json_ready(value.tolist())
    if isinstance(value, np.floating):
        number = float(value)
        return None if math.isnan(number) else number
    if isinstance(value, float):
        return None if math.isnan(value) else value
    if isinstance(value, np.integer):
        return int(value)
    return value

