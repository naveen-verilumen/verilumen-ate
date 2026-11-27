"""Phase 11 evaluation-only hybrid prior.

The mixture is a weighted sum of the existing Random Forest and historical
frequency priors in log-odds. The existing Naive Bayes agent then ranks
patterns. Nothing in this module is registered as a dashboard policy, and the
production default remains ``ml_adaptive``.
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from evaluation.phase7_online import EVALUATION_SEED, _flatten, _packaged, run_online_session
from ml.dataset_paths import hash_raw_sidecar, iter_unfollowed
from ml.phase3_data import N_PATTERNS, Catalog, load_catalog, project_root
from ml.phase3_eval import lodo_partitions, lolo_partitions
from recommendation.frequency_policy import (
    POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES,
    POLICY_RANDOM_FOREST_NAIVE_BAYES,
)
from recommendation.phase4_engine import rank_patterns
from recommendation.phase4_relationships import PROBABILITY_CLIP, logit, sigmoid
from recommendation.phase5_eval import EVALUATION_SEEDS
from recommendation.policies import DEFAULT_DASHBOARD_POLICY, DASHBOARD_POLICIES
from recommendation.recommender import (
    AdaptiveHistory,
    AdaptivePatternAgent,
    forest_naive_bayes_history,
    frequency_naive_bayes_history,
)

# Internal tag required by AdaptiveHistory. It is not a public policy id.
# Intermediate mixtures are not ML Adaptive; the benchmark's ml_adaptive row
# uses the original forest history object.
HYBRID_CARRIER_POLICY = POLICY_RANDOM_FOREST_NAIVE_BAYES

POLICIES = (
    ("frequency_adaptive", 0.0),
    ("hybrid_25", 0.25),
    ("hybrid_50", 0.50),
    ("hybrid_75", 0.75),
    ("ml_adaptive", 1.0),
)
HYBRID_NAMES = ("hybrid_25", "hybrid_50", "hybrid_75")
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
LOWER_IS_BETTER = ("patterns_to_50pct", "patterns_to_75pct", "mean_rank")
HIGHER_IS_BETTER = ("precision_at_10", "precision_at_20")
EARLY_METRICS = ("precision_at_5", "mrr")
DISCOVERY_FIELDS = (
    "patterns_to_25pct",
    "patterns_to_50pct",
    "patterns_to_75pct",
    "patterns_to_90pct",
    "patterns_to_100pct",
)
TABLE_FIELDS = (
    "precision_at_5",
    "precision_at_10",
    "precision_at_20",
    "mean_rank",
    "mrr",
    "patterns_to_25pct",
    "patterns_to_50pct",
    "patterns_to_75pct",
    "patterns_to_90pct",
    "patterns_to_100pct",
)

PROMOTION_SENTENCE = (
    "ML Adaptive remains the strongest evaluated policy. No hybrid configuration earned promotion."
)


def hybrid_log_odds_prior(p_rf: np.ndarray, p_freq: np.ndarray, alpha: float) -> np.ndarray:
    """Combine two priors in log-odds and return the sigmoid probability.

    ``logit`` applies the existing ``PROBABILITY_CLIP`` before the log-odds.
    This is not a weighted average of the probabilities.
    """
    weight = float(alpha)
    if not 0.0 <= weight <= 1.0:
        raise ValueError("alpha must be between 0 and 1")
    rf = np.asarray(p_rf, dtype=np.float64)
    freq = np.asarray(p_freq, dtype=np.float64)
    if rf.ndim != 1 or rf.shape != freq.shape:
        raise ValueError("priors must be one probability per pattern")
    log_odds = weight * logit(rf) + (1.0 - weight) * logit(freq)
    return sigmoid(log_odds)


def formula_history(frequency_history: AdaptiveHistory, forest_history: AdaptiveHistory, alpha: float) -> AdaptiveHistory:
    """Build an agent history whose prior is the log-odds mixture.

    Alpha 0 uses the frequency policy tag and alpha 1 uses the forest policy
    tag so the existing agent accepts the history. Intermediate mixtures use
    the forest tag only as a carrier. The evaluation label is separate.
    """
    weight = float(alpha)
    prior = hybrid_log_odds_prior(forest_history.prior, frequency_history.prior, weight)
    if weight == 0.0:
        policy = frequency_history.policy
    else:
        policy = HYBRID_CARRIER_POLICY
    return AdaptiveHistory(
        prior=prior,
        relationship=forest_history.relationship,
        policy=policy,
        structured_failure_count=frequency_history.structured_failure_count,
        structured_failure_rate=frequency_history.structured_failure_rate,
        history_size=frequency_history.history_size,
    )


def evaluation_history(frequency_history: AdaptiveHistory, forest_history: AdaptiveHistory, alpha: float) -> AdaptiveHistory:
    """Return the history the benchmark agent should score.

    The endpoints are the existing history objects after the log-odds formula
    has been checked against them. Intermediate alphas are formula histories.
    """
    assert_endpoint_equivalence(frequency_history, forest_history)
    weight = float(alpha)
    if weight == 0.0:
        return frequency_history
    if weight == 1.0:
        return forest_history
    assert_log_odds_between(forest_history.prior, frequency_history.prior, weight)
    return formula_history(frequency_history, forest_history, weight)


def assert_endpoint_equivalence(frequency_history: AdaptiveHistory, forest_history: AdaptiveHistory) -> None:
    """Stop the study if alpha 0 or 1 leaves the existing prior."""
    rf = np.asarray(forest_history.prior, dtype=np.float64)
    freq = np.asarray(frequency_history.prior, dtype=np.float64)
    zero = hybrid_log_odds_prior(rf, freq, 0.0)
    one = hybrid_log_odds_prior(rf, freq, 1.0)
    if not np.allclose(zero, freq, rtol=0.0, atol=1e-10):
        raise RuntimeError(
            "alpha=0 hybrid prior does not reproduce the frequency prior; "
            f"max abs diff {float(np.max(np.abs(zero - freq)))}"
        )
    if not np.allclose(one, rf, rtol=0.0, atol=1e-10):
        raise RuntimeError(
            "alpha=1 hybrid prior does not reproduce the random-forest prior; "
            f"max abs diff {float(np.max(np.abs(one - rf)))}"
        )
    pattern_ids = list(range(1, rf.shape[0] + 1))
    if rank_patterns(zero, pattern_ids) != rank_patterns(freq, pattern_ids):
        raise RuntimeError("alpha=0 ranking diverges from Frequency Adaptive")
    if rank_patterns(one, pattern_ids) != rank_patterns(rf, pattern_ids):
        raise RuntimeError("alpha=1 ranking diverges from ML Adaptive")
    _assert_relationships_match(frequency_history, forest_history)


def assert_log_odds_between(p_rf: np.ndarray, p_freq: np.ndarray, alpha: float) -> None:
    """An interior mixture is a convex combination of the two log-odds."""
    mixed = hybrid_log_odds_prior(p_rf, p_freq, alpha)
    actual = logit(mixed)
    expected = float(alpha) * logit(p_rf) + (1.0 - float(alpha)) * logit(p_freq)
    if not np.allclose(actual, expected, rtol=0.0, atol=1e-8):
        raise RuntimeError("hybrid log-odds left the convex combination")
    low = np.minimum(logit(p_rf), logit(p_freq))
    high = np.maximum(logit(p_rf), logit(p_freq))
    if np.any(actual < low - 1e-8) or np.any(actual > high + 1e-8):
        raise RuntimeError("hybrid log-odds left the interval between the two priors")


def fold_histories(catalog: Catalog, split: str, held: list[int], history: list[int]) -> tuple[AdaptiveHistory, AdaptiveHistory]:
    """Fit both existing priors on one leakage-safe fold."""
    _assert_partition(catalog, split, held, history)
    if split == "lodo":
        frequency_history = frequency_naive_bayes_history(catalog, holdout_index=held[0])
        forest_history = forest_naive_bayes_history(catalog, holdout_index=held[0])
    elif split == "lolo":
        frequency_history = frequency_naive_bayes_history(catalog, history_indices=history)
        forest_history = forest_naive_bayes_history(
            catalog,
            history_indices=history,
            lot_directory=catalog.lot_directory[held[0]],
            include_same_lot=False,
        )
    else:
        raise ValueError(split)
    _assert_history_matches(catalog, history, frequency_history, forest_history)
    assert_endpoint_equivalence(frequency_history, forest_history)
    return frequency_history, forest_history


def run_hybrid_evaluation(root: Path | None = None) -> dict:
    """Run LODO and LOLO online sessions for the five evaluation labels.

    Raises if alpha 0 or 1 diverges from the existing agents, or if a protected
    file changes while the sessions run. This function does not write reports.
    """
    base = root or project_root()
    if DEFAULT_DASHBOARD_POLICY != "ml_adaptive":
        raise RuntimeError("production default left ml_adaptive")
    if set(DASHBOARD_POLICIES) != {"ml_adaptive", "frequency_adaptive"}:
        raise RuntimeError("dashboard policy registry changed")
    fingerprint = _fingerprint(base)
    catalog = load_catalog(base)
    print("phase11 hybrid evaluation", flush=True)
    lodo = _evaluate_split(catalog, "lodo")
    lolo = _evaluate_split(catalog, "lolo")
    if _fingerprint(base) != fingerprint:
        raise RuntimeError("the hybrid evaluation changed a protected file")
    per_die = lodo["per_die"] + lolo["per_die"]
    grouped = _index_dies(per_die)
    payload = {
        "phase": 11,
        "evaluation_only": True,
        "production_policy_unchanged": "ml_adaptive",
        "dataset": "synthetic",
        "formula": (
            "L_HYBRID = alpha * logit(P_RF) + (1 - alpha) * logit(P_FREQ); "
            "P_HYBRID = sigmoid(L_HYBRID); "
            "L_ADAPTIVE = L_HYBRID + L_NB; "
            "adaptive_score = sigmoid(L_ADAPTIVE)"
        ),
        "combination_space": "log_odds",
        "probability_clip": PROBABILITY_CLIP,
        "seed": EVALUATION_SEED,
        "phase5_seeds_not_refit": list(EVALUATION_SEEDS),
        "previously_measured": _previously_measured(base),
        "prior_range": {
            "random_forest_min": min(lodo["rf_min"], lolo["rf_min"]),
            "random_forest_max": max(lodo["rf_max"], lolo["rf_max"]),
            "frequency_min": min(lodo["freq_min"], lolo["freq_min"]),
            "frequency_max": max(lodo["freq_max"], lolo["freq_max"]),
            "random_forest_values_outside_clip": lodo["rf_outside_clip"] + lolo["rf_outside_clip"],
        },
        "endpoint_equivalence_passed": True,
        "leakage_checks_passed": True,
        "lodo": _public_split(lodo, grouped, "lodo"),
        "lolo": _public_split(lolo, grouped, "lolo"),
        "contrasts": {
            "lodo": _contrasts(grouped, "lodo"),
            "lolo": _contrasts(grouped, "lolo"),
        },
        "per_die": per_die,
        "predictions": lodo["predictions"] + lolo["predictions"],
        "protected_files_unchanged": True,
        "protected_file_count": len(fingerprint),
    }
    payload["decision"] = _decision(payload)
    print(
        "phase11 LODO patterns_to_50",
        {name: payload["lodo"]["policies"][name]["patterns_to_50pct"] for name, _alpha in POLICIES},
        "decision",
        payload["decision"]["recommendation"],
        flush=True,
    )
    return payload


def write_hybrid_reports(results: dict, root: Path | None = None) -> None:
    """Write Phase 11 artifacts only. Existing reports are not opened for write."""
    base = root or project_root()
    before = _fingerprint(base)
    reports = base / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    document = _narrative(results)
    (reports / "phase11_hybrid_report.md").write_text(document, encoding="utf-8")
    (base / "docs" / "PHASE11_HYBRID_POLICY_EVALUATION.md").write_text(document, encoding="utf-8")
    _write_csv(reports / "phase11_hybrid_per_die.csv", results["per_die"], _PER_DIE_FIELDS)
    _write_csv(reports / "phase11_hybrid_predictions.csv", results["predictions"], _PREDICTION_FIELDS)
    _write_csv(reports / "phase11_hybrid_summary.csv", _summary_rows(results), _SUMMARY_FIELDS)
    public = {key: value for key, value in results.items() if key != "predictions"}
    (reports / "phase11_hybrid_results.json").write_text(
        json.dumps(_jsonable(public), indent=2),
        encoding="utf-8",
    )
    if _fingerprint(base) != before:
        raise RuntimeError("writing Phase 11 reports changed a protected file")


def _evaluate_split(catalog: Catalog, split: str) -> dict:
    slots = {name: [None] * catalog.n_dies for name, _alpha in POLICIES}
    per_die: list[dict] = []
    predictions: list[dict] = []
    rf_min = 1.0
    rf_max = 0.0
    freq_min = 1.0
    freq_max = 0.0
    rf_outside = 0
    folds = _folds(catalog, split)
    for index, (held, history) in enumerate(folds, start=1):
        print(f"phase11 {split} fold {index}/{len(folds)} held {len(held)}", flush=True)
        frequency_history, forest_history = fold_histories(catalog, split, held, history)
        rf = np.asarray(forest_history.prior, dtype=np.float64)
        freq = np.asarray(frequency_history.prior, dtype=np.float64)
        rf_min = min(rf_min, float(rf.min()))
        rf_max = max(rf_max, float(rf.max()))
        freq_min = min(freq_min, float(freq.min()))
        freq_max = max(freq_max, float(freq.max()))
        rf_outside += int(np.sum((rf < PROBABILITY_CLIP) | (rf > 1.0 - PROBABILITY_CLIP)))
        for die in held:
            labels = catalog.label[die].astype(int)
            compare = ["FAIL" if catalog.fail_records[die, slot] > 0 else "PASS" for slot in range(N_PATTERNS)]
            produced: dict[str, dict] = {}
            for name, alpha in POLICIES:
                history_for_agent = evaluation_history(frequency_history, forest_history, alpha)
                static_order = rank_patterns(history_for_agent.prior, list(range(1, N_PATTERNS + 1)))
                session = _session(catalog, die, AdaptivePatternAgent(history_for_agent), compare, static_order)
                if alpha in (0.0, 1.0):
                    formula = formula_history(frequency_history, forest_history, alpha)
                    formula_order = rank_patterns(formula.prior, list(range(1, N_PATTERNS + 1)))
                    formula_session = _session(catalog, die, AdaptivePatternAgent(formula), compare, formula_order)
                    if formula_session["pattern_ids"] != session["pattern_ids"]:
                        raise RuntimeError(
                            f"alpha={alpha} trajectory diverges from the existing policy on "
                            f"{catalog.lot_key[die]}/{catalog.die_key[die]}"
                        )
                produced[name] = session
                slots[name][die] = session["slots"]
                flat = _flatten(record_from_slots_labels(labels, session["slots"]))
                per_die.append(
                    {
                        "split": split,
                        "lot_id": catalog.lot_key[die],
                        "die_id": catalog.die_key[die],
                        "policy": name,
                        "rf_weight": alpha,
                        "frequency_weight": 1.0 - alpha,
                        "structured_failures": int(labels.sum()),
                        **flat,
                    }
                )
                for step in session["steps"]:
                    predictions.append(
                        {
                            "split": split,
                            "lot_id": step["lot_id"],
                            "die_id": step["die_id"],
                            "policy": name,
                            "rf_weight": alpha,
                            "frequency_weight": 1.0 - alpha,
                            "step": step["step"],
                            "pattern_id": step["pattern_id"],
                            "agent_score": step["agent_score"],
                            "observation": step["observation"],
                            "cumulative_structured_failures": step["cumulative_structured_failures"],
                        }
                    )
    policies = {}
    dispersion = {}
    for name, _alpha in POLICIES:
        if any(row is None for row in slots[name]):
            raise RuntimeError(f"{split} did not score every die for {name}")
        policies[name] = _packaged(catalog, slots[name])
        dispersion[name] = {
            field: _spread(
                [
                    row[field]
                    for row in per_die
                    if row["policy"] == name and row["structured_failures"] > 0 and row[field] is not None
                ]
            )
            for field in DISCOVERY_FIELDS
        }
    positive = sum(
        1
        for row in per_die
        if row["policy"] == "ml_adaptive" and row["structured_failures"] > 0
    )
    return {
        "policies": policies,
        "dispersion": dispersion,
        "positive_dies": positive,
        "per_die": per_die,
        "predictions": predictions,
        "rf_min": rf_min,
        "rf_max": rf_max,
        "freq_min": freq_min,
        "freq_max": freq_max,
        "rf_outside_clip": rf_outside,
    }


def record_from_slots_labels(labels: np.ndarray, slots: list[int]) -> dict:
    from recommendation.phase4_eval import record_from_slots

    return record_from_slots(labels, slots)


def _session(catalog: Catalog, die: int, agent: AdaptivePatternAgent, compare: list[str], static_order: list[int]) -> dict:
    labels = catalog.label[die]

    def metric_label(pattern_id: int) -> int:
        return int(labels[pattern_id - 1])

    return run_online_session(
        agent,
        catalog.die_key[die],
        catalog.lot_key[die],
        compare,
        metric_label,
        static_order,
        fold=die,
    )


def _folds(catalog: Catalog, split: str) -> list[tuple[list[int], list[int]]]:
    if split == "lodo":
        return [([die], history) for die, history in lodo_partitions(catalog)]
    if split == "lolo":
        return [(held, history) for _lot, held, history in lolo_partitions(catalog)]
    raise ValueError(split)


def _assert_partition(catalog: Catalog, split: str, held: list[int], history: list[int]) -> None:
    if not held or not history:
        raise AssertionError("a fold needs held-out dies and history dies")
    if set(held) & set(history):
        raise AssertionError("a held-out die is inside the history index")
    if set(held) | set(history) != set(range(catalog.n_dies)):
        raise AssertionError("fold indexes do not cover the catalog")
    if split == "lolo":
        lot = catalog.lot_directory[held[0]]
        if any(catalog.lot_directory[index] == lot for index in history):
            raise AssertionError("LOLO history contains the held-out lot")
        if any(catalog.lot_directory[index] != lot for index in held):
            raise AssertionError("LOLO held dies are not a single lot")


def _assert_history_matches(catalog: Catalog, history: list[int], frequency_history: AdaptiveHistory, forest_history: AdaptiveHistory) -> None:
    rows = np.asarray(history, dtype=int)
    expected = catalog.label[rows].astype(np.float64)
    for prepared, label in ((frequency_history, "frequency"), (forest_history, "random forest")):
        if prepared.history_size != len(history):
            raise AssertionError(f"{label} history size is not the eligible history")
        if prepared.relationship.structured_labels.shape[0] != len(history):
            raise AssertionError(f"{label} relationship includes a row outside the history")
        if not np.array_equal(prepared.relationship.structured_labels, expected):
            raise AssertionError(f"{label} relationship labels are not the history labels")
    if frequency_history.policy != POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES:
        raise AssertionError("frequency history left its policy")
    if forest_history.policy != POLICY_RANDOM_FOREST_NAIVE_BAYES:
        raise AssertionError("forest history left its policy")


def _assert_relationships_match(frequency_history: AdaptiveHistory, forest_history: AdaptiveHistory) -> None:
    if not np.array_equal(frequency_history.relationship.structured_labels, forest_history.relationship.structured_labels):
        raise AssertionError("frequency and forest relationship labels differ")
    if not np.allclose(frequency_history.relationship.llr_fail, forest_history.relationship.llr_fail):
        raise AssertionError("frequency and forest likelihood ratios differ")
    if not np.allclose(frequency_history.relationship.llr_pass, forest_history.relationship.llr_pass):
        raise AssertionError("frequency and forest likelihood ratios differ")


def _public_split(split_payload: dict, grouped: dict, split: str) -> dict:
    return {
        "positive_dies": split_payload["positive_dies"],
        "policies": split_payload["policies"],
        "dispersion": split_payload["dispersion"],
        "versus_ml_adaptive": {
            name: _paired(grouped, split, name, "ml_adaptive") for name, _alpha in POLICIES
        },
        "versus_frequency_adaptive": {
            name: _paired(grouped, split, name, "frequency_adaptive") for name, _alpha in POLICIES
        },
    }


def _index_dies(rows: list[dict]) -> dict:
    grouped: dict[tuple[str, str, str], dict[str, dict]] = {}
    for row in rows:
        grouped.setdefault((row["split"], row["lot_id"], row["die_id"]), {})[row["policy"]] = row
    return grouped


def _paired(grouped: dict, split: str, left: str, right: str) -> dict:
    wins = ties = losses = skipped = 0
    for (row_split, _lot, _die), policies in grouped.items():
        if row_split != split:
            continue
        outcome = _fewer(policies[left]["patterns_to_50pct"], policies[right]["patterns_to_50pct"])
        if outcome is None:
            skipped += 1
        elif outcome is True:
            wins += 1
        elif policies[left]["patterns_to_50pct"] == policies[right]["patterns_to_50pct"]:
            ties += 1
        else:
            losses += 1
    return {
        "wins": wins,
        "ties": ties,
        "losses": losses,
        "skipped_without_structured_failures": skipped,
        "compared_on": "patterns_to_50pct",
    }


def _fewer(left, right):
    if left is None or right is None:
        return None
    return bool(left < right)


def _contrasts(grouped: dict, split: str) -> dict:
    return {
        "hybrid_25_beats_ml": _beats(grouped, split, "hybrid_25", ("ml_adaptive",)),
        "hybrid_50_beats_ml": _beats(grouped, split, "hybrid_50", ("ml_adaptive",)),
        "hybrid_75_beats_ml": _beats(grouped, split, "hybrid_75", ("ml_adaptive",)),
        "ml_beats_every_hybrid": _beats(grouped, split, "ml_adaptive", HYBRID_NAMES),
        "frequency_beats_every_hybrid": _beats(grouped, split, "frequency_adaptive", HYBRID_NAMES),
    }


def _beats(grouped: dict, split: str, winner: str, others: tuple[str, ...]) -> list[str]:
    names = []
    for (row_split, lot, die), policies in grouped.items():
        if row_split != split:
            continue
        left = policies[winner]["patterns_to_50pct"]
        if left is None:
            continue
        if all(policies[name]["patterns_to_50pct"] is not None and left < policies[name]["patterns_to_50pct"] for name in others):
            names.append(f"{lot}/{die}")
    return sorted(names)


def _spread(values: list[float]) -> dict:
    if not values:
        return {"mean": None, "std": None, "min": None, "max": None, "count": 0}
    array = np.asarray(values, dtype=np.float64)
    std = float(array.std(ddof=1)) if array.size > 1 else 0.0
    return {
        "mean": float(array.mean()),
        "std": std,
        "min": float(array.min()),
        "max": float(array.max()),
        "count": int(array.size),
    }


def _decision(results: dict) -> dict:
    best_name = _best_hybrid_name(results["lodo"]["policies"])
    best_alpha = dict(POLICIES)[best_name]
    lodo_ml = results["lodo"]["policies"]["ml_adaptive"]
    lolo_ml = results["lolo"]["policies"]["ml_adaptive"]
    best_lodo = results["lodo"]["policies"][best_name]
    best_lolo = results["lolo"]["policies"][best_name]
    both_splits = []
    lodo_only = []
    for name in HYBRID_NAMES:
        lodo_ok = _dominates(
            results["lodo"]["policies"][name], lodo_ml, results["lodo"]["versus_ml_adaptive"][name]
        )
        lolo_ok = _dominates(
            results["lolo"]["policies"][name], lolo_ml, results["lolo"]["versus_ml_adaptive"][name]
        )
        early_ok = _early_not_worse(results["lodo"]["policies"][name], lodo_ml) and _early_not_worse(
            results["lolo"]["policies"][name], lolo_ml
        )
        if lodo_ok and lolo_ok and early_ok:
            both_splits.append(name)
        elif lodo_ok:
            lodo_only.append(name)
    chosen = None
    if both_splits:
        chosen = _best_hybrid_name({name: results["lodo"]["policies"][name] for name in both_splits})
        recommendation = "PROMOTE HYBRID FOR FURTHER TESTING"
        sentence = (
            f"{chosen} clears the multi-die rule on both LODO and LOLO. "
            "Further testing is the recommendation. It is not installed as the production policy."
        )
    elif lodo_only:
        recommendation = "CONSIDER HYBRID"
        sentence = (
            f"{', '.join(lodo_only)} improves the LODO primary metrics with more paired wins than losses. "
            "Leave-one-lot-out does not confirm that advantage. "
            + PROMOTION_SENTENCE
        )
    else:
        recommendation = "KEEP ML ADAPTIVE"
        sentence = PROMOTION_SENTENCE
    return {
        "recommendation": recommendation,
        "best_hybrid": best_name,
        "best_hybrid_alpha": best_alpha,
        "promoted_hybrid": chosen if recommendation == "PROMOTE HYBRID FOR FURTHER TESTING" else None,
        "sentence": sentence,
        "lodo_patterns_to_50_improved": best_lodo["patterns_to_50pct"] < lodo_ml["patterns_to_50pct"],
        "lodo_precision_at_10_improved": best_lodo["precision_at_10"] > lodo_ml["precision_at_10"],
        "lodo_precision_at_20_improved": best_lodo["precision_at_20"] > lodo_ml["precision_at_20"],
        "lolo_patterns_to_50_improved": best_lolo["patterns_to_50pct"] < lolo_ml["patterns_to_50pct"],
        "lolo_precision_at_10_improved": best_lolo["precision_at_10"] > lolo_ml["precision_at_10"],
        "lolo_precision_at_20_improved": best_lolo["precision_at_20"] > lolo_ml["precision_at_20"],
        "rule": (
            "A hybrid is eligible for further testing only when, on both LODO and LOLO, "
            "patterns to 50%, patterns to 75%, and mean rank are no worse than ML Adaptive, "
            "P@10 and P@20 are no worse, at least one of those five is strictly better, "
            "paired wins on patterns to 50% exceed losses, and P@5 and MRR are no worse. "
            "One improved metric is not enough."
        ),
    }


def _dominates(candidate: dict, baseline: dict, paired: dict) -> bool:
    if paired["wins"] <= paired["losses"]:
        return False
    for key in LOWER_IS_BETTER:
        if candidate[key] > baseline[key]:
            return False
    for key in HIGHER_IS_BETTER:
        if candidate[key] < baseline[key]:
            return False
    improved = any(candidate[key] < baseline[key] for key in LOWER_IS_BETTER) or any(
        candidate[key] > baseline[key] for key in HIGHER_IS_BETTER
    )
    return improved


def _early_not_worse(candidate: dict, baseline: dict) -> bool:
    return all(candidate[key] >= baseline[key] for key in EARLY_METRICS)


def _best_hybrid_name(policies: dict) -> str:
    def sort_key(name: str) -> tuple:
        row = policies[name]
        return (
            row["patterns_to_50pct"],
            row["patterns_to_75pct"],
            -row["precision_at_10"],
            row["mean_rank"],
            -row["precision_at_20"],
            -row["precision_at_5"],
        )

    names = [name for name in HYBRID_NAMES if name in policies]
    return min(names, key=sort_key)


def _previously_measured(root: Path) -> dict:
    path = root / "reports" / "scoring_correction_results.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    measured = {
        "source": "reports/scoring_correction_results.json",
        "note": "Previously measured scoring-correction result. These figures are not Phase 11 measurements.",
        "archived_phase7_random_forest_naive_bayes_patterns_to_50pct": payload[
            "archived_phase7_random_forest_naive_bayes_patterns_to_50pct"
        ],
    }
    for split in ("lodo", "lolo"):
        methods = payload[split]["methods"]
        measured[split] = {
            "ml_adaptive": {field: methods["random_forest_naive_bayes"][field] for field in METRIC_FIELDS},
            "frequency_adaptive": {field: methods["historical_frequency_naive_bayes"][field] for field in METRIC_FIELDS},
        }
    return measured


def _narrative(results: dict) -> str:
    decision = results["decision"]
    archived = results["previously_measured"]
    lines = [
        "# Phase 11 hybrid policy evaluation",
        "",
        "This is an offline evaluation on the synthetic dataset. It does not change the production policy, the dashboard, the API, the Naive Bayes update, or the existing ML Adaptive and Frequency Adaptive implementations. The dashboard default remains `ml_adaptive`.",
        "",
        "## Why the hybrid was tested",
        "",
        "Phase 10 inspected one die and found that the Random Forest prior and the historical frequency prior rank structured-failure patterns differently. That audit said a hybrid should not be built from one die. Phase 11 asks whether a log-odds mixture of those two existing priors, followed by the existing Naive Bayes update, discovers structured-failing patterns sooner across the same leave-one-die-out and leave-one-lot-out protocol used for the adaptive agent.",
        "",
        "## Formula",
        "",
        "For each pattern i, P_RF(i) is the existing Random Forest probability and P_FREQ(i) is the existing clipped historical structured-failure rate. Both pass through the existing logit clip before the mixture:",
        "",
        "```text",
        "L_RF(i) = logit(P_RF(i))",
        "L_FREQ(i) = logit(P_FREQ(i))",
        "L_HYBRID(i) = alpha * L_RF(i) + (1 - alpha) * L_FREQ(i)",
        "P_HYBRID(i) = sigmoid(L_HYBRID(i))",
        "L_ADAPTIVE(i) = L_HYBRID(i) + L_NB(i)",
        "adaptive_score(i) = sigmoid(L_ADAPTIVE(i))",
        "```",
        "",
        f"The clip inside `logit` is `{PROBABILITY_CLIP}`. L_NB is the existing Laplace likelihood ratio from observations already revealed on the current die. Empty state ranks by the prior. After an observation, the existing engine ranks by `logit(prior) + likelihood ratio` and displays the sigmoid of that log-odds. Storing P_HYBRID as the prior reuses that engine. Probabilities are not averaged.",
        "",
        "Alpha 0 is Frequency Adaptive and alpha 1 is ML Adaptive. The study checked that the formula reproduces those priors and that a full `start_new_die` / `recommend_next` / `observe` trajectory matches the existing agent on every held-out die. Intermediate labels `hybrid_25`, `hybrid_50`, and `hybrid_75` use alpha 0.25, 0.50, and 0.75. They are evaluation labels. `AdaptiveHistory` still requires an existing internal policy tag, so an intermediate mixture carries `random_forest_naive_bayes` only to be accepted by the agent. That object is not the ML Adaptive benchmark row, and it is not in the dashboard registry.",
        "",
        "## Why log-odds",
        "",
        "The Naive Bayes step adds a likelihood ratio to the logit of the prior. A weighted average of probabilities is not that quantity, and it would treat a change from 0.01 to 0.02 like a change from 0.50 to 0.51. Combining the priors in log-odds puts them in the same space as the update that already runs.",
        "",
        "## Evaluation protocol",
        "",
        "The splits are the existing leave-one-die-out and leave-one-lot-out partitions. LODO history is every other die, including other dies from the same lot, matching the Phase 7 agent evaluation. LOLO history excludes the entire held-out lot, and the forest features for that fold are built with `include_same_lot=False`. The held-out die's structured labels are not history rows and are not model targets.",
        "",
        "Each die is executed by the public agent. The loop recommends one unexecuted pattern, reveals only that pattern's PASS/FAIL compare result (`fail_records > 0` means FAIL), calls `observe`, and ranks again. The structured label is read only after `observe`, and only to score the metric. The agent never receives it. Unexecuted compare results stay inside the simulator.",
        "",
        f"The forest pipeline keeps `random_state={EVALUATION_SEED}`. Phase 5 seeds {list(EVALUATION_SEEDS)} stress observation order for a different study; the canonical adaptive digest in that study was identical across those seeds. Phase 11 does not refit the forest at those seeds and does not add a new random protocol. Dispersion below is the sample standard deviation across positive dies.",
        "",
        "Paired wins, ties, and losses use patterns required to discover 50% of the structured failures. Fewer patterns is a win. Dies with no structured failures are skipped. A hybrid is not treated as better because one macro metric moves.",
        "",
        "## Previously measured baselines",
        "",
        (
            "The scoring-correction report previously measured LODO patterns to 50% as "
            f"{_fmt(archived['lodo']['ml_adaptive']['patterns_to_50pct'], 2)} for random forest plus Naive Bayes and "
            f"{_fmt(archived['lodo']['frequency_adaptive']['patterns_to_50pct'], 2)} for frequency plus Naive Bayes. "
            f"The archived Phase 7 figure for the forest agent is {archived['archived_phase7_random_forest_naive_bayes_patterns_to_50pct']}. "
            "Those files were not rewritten. Tables below are new Phase 11 measurements of the same online agent."
        ),
        "",
        _agreement_sentence(results),
        "",
        "## LODO results",
        "",
        f"Positive held-out dies: {results['lodo']['positive_dies']}.",
        "",
        _metric_table(results["lodo"]["policies"]),
        "",
        _dispersion_lines(results["lodo"]["dispersion"]),
        "",
        "Recall@5, Recall@10, and Recall@20 are in `reports/phase11_hybrid_results.json` and `reports/phase11_hybrid_summary.csv`.",
        "",
        "## LOLO results",
        "",
        f"Positive held-out dies: {results['lolo']['positive_dies']}.",
        "",
        _metric_table(results["lolo"]["policies"]),
        "",
        _dispersion_lines(results["lolo"]["dispersion"]),
        "",
        "## Comparison against ML Adaptive",
        "",
        "Wins mean fewer patterns to 50% than ML Adaptive.",
        "",
        _pair_table(results, "versus_ml_adaptive", "Wins vs ML", "Ties vs ML", "Losses vs ML"),
        "",
        "## Comparison against Frequency Adaptive",
        "",
        "Wins mean fewer patterns to 50% than Frequency Adaptive.",
        "",
        _pair_table(results, "versus_frequency_adaptive", "Wins vs Frequency", "Ties vs Frequency", "Losses vs Frequency"),
        "",
        "## Per-die wins, ties, and losses",
        "",
        "Every positive die is in `reports/phase11_hybrid_per_die.csv`. The lists below are the dies each side wins on patterns to 50%. Empty means no such die.",
        "",
        _contrast_section(results),
        "",
        "## Robustness across seeds",
        "",
        (
            f"The benchmark seed is {EVALUATION_SEED}, the forest training seed. "
            f"Phase 5 established seeds {list(EVALUATION_SEEDS)}. "
            "The adaptive agent does not draw from those seeds, and this phase does not refit a forest for each of them. "
            "A unit test reseeds NumPy with each of those seeds and checks that the hybrid trajectory is identical. "
            "The mean, sample standard deviation, minimum, and maximum in this report are across positive dies."
        ),
        "",
        "## Leakage validation",
        "",
        "The run rejected a fold if a held-out die was in the history, if relationship rows were not exactly the history labels, or if a LOLO history die belonged to the held-out lot. LOLO forest features were requested with same-lot features off. Unit tests additionally check that a hidden structured label and an unexecuted compare result do not change the next recommendation, that the first recommendation is the static hybrid prior, and that a PASS versus a FAIL on the observed pattern is what changes the Naive Bayes ranking.",
        "",
        f"Endpoint equivalence passed: {results['endpoint_equivalence_passed']}. Leakage checks passed: {results['leakage_checks_passed']}. Protected files unchanged: {results['protected_files_unchanged']}.",
        "",
        (
            f"Random Forest probabilities observed in these folds ranged from {_fmt(results['prior_range']['random_forest_min'], 6)} to {_fmt(results['prior_range']['random_forest_max'], 6)}. "
            f"Values outside the logit clip: {results['prior_range']['random_forest_values_outside_clip']}."
        ),
        "",
        "## Does the hybrid improve ML Adaptive?",
        "",
        decision["sentence"],
        "",
        _improvement_paragraph(results),
        "",
        "## Which alpha performed best",
        "",
        (
            f"Among the three mixtures, `{decision['best_hybrid']}` (alpha {decision['best_hybrid_alpha']:.2f}) "
            "has the best LODO patterns-to-50% result, with patterns to 75%, P@10, mean rank, P@20, and P@5 as tie breaks. "
            "Best among the mixtures is not the same claim as better than ML Adaptive."
        ),
        "",
        "## Meaningful or marginal",
        "",
        _magnitude_paragraph(results),
        "",
        "## Production promotion",
        "",
        f"Recommendation: **{decision['recommendation']}**.",
        "",
        decision["rule"],
        "",
        "The production default remains `ml_adaptive`. No hybrid was added to the dashboard or the API.",
        "",
    ]
    return "\n".join(lines)


def _agreement_sentence(results: dict) -> str:
    sentences = []
    for split in ("lodo", "lolo"):
        fresh = results[split]["policies"]
        old = results["previously_measured"][split]
        ml_gap = abs(fresh["ml_adaptive"]["patterns_to_50pct"] - old["ml_adaptive"]["patterns_to_50pct"])
        freq_gap = abs(fresh["frequency_adaptive"]["patterns_to_50pct"] - old["frequency_adaptive"]["patterns_to_50pct"])
        sentences.append(
            f"Phase 11 remeasured {split.upper()} patterns to 50% as "
            f"{_fmt(fresh['ml_adaptive']['patterns_to_50pct'], 2)} for ML Adaptive and "
            f"{_fmt(fresh['frequency_adaptive']['patterns_to_50pct'], 2)} for Frequency Adaptive. "
            f"The absolute gaps from the previously measured scoring-correction figures are {ml_gap:.4f} and {freq_gap:.4f}."
        )
    return " ".join(sentences)


def _metric_table(policies: dict) -> str:
    header = (
        "| Policy | RF Weight | Freq Weight | P@5 | P@10 | P@20 | Mean Rank | MRR | 25% | 50% | 75% | 90% | 100% |"
    )
    bar = "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"
    rows = [header, bar]
    for name, alpha in POLICIES:
        row = policies[name]
        rows.append(
            "| "
            + " | ".join(
                [
                    name,
                    f"{alpha:.2f}",
                    f"{1.0 - alpha:.2f}",
                    _fmt(row["precision_at_5"], 3),
                    _fmt(row["precision_at_10"], 3),
                    _fmt(row["precision_at_20"], 3),
                    _fmt(row["mean_rank"], 2),
                    _fmt(row["mrr"], 3),
                    _fmt(row["patterns_to_25pct"], 2),
                    _fmt(row["patterns_to_50pct"], 2),
                    _fmt(row["patterns_to_75pct"], 2),
                    _fmt(row["patterns_to_90pct"], 2),
                    _fmt(row["patterns_to_100pct"], 2),
                ]
            )
            + " |"
        )
    return "\n".join(rows)


def _dispersion_lines(dispersion: dict) -> str:
    lines = ["Patterns to 50% across positive dies (mean, sample std, min, max):", ""]
    for name, _alpha in POLICIES:
        spread = dispersion[name]["patterns_to_50pct"]
        lines.append(
            f"- {name}: {_fmt(spread['mean'], 2)}, std {_fmt(spread['std'], 2)}, min {_fmt(spread['min'], 2)}, max {_fmt(spread['max'], 2)}"
        )
    return "\n".join(lines)


def _pair_table(results: dict, key: str, win_name: str, tie_name: str, loss_name: str) -> str:
    blocks = []
    for split in ("lodo", "lolo"):
        blocks.append(f"### {split.upper()}")
        blocks.append("")
        blocks.append(f"| Policy | {win_name} | {tie_name} | {loss_name} |")
        blocks.append("| --- | ---: | ---: | ---: |")
        for name, _alpha in POLICIES:
            row = results[split][key][name]
            blocks.append(f"| {name} | {row['wins']} | {row['ties']} | {row['losses']} |")
        blocks.append("")
    return "\n".join(blocks).rstrip()


def _contrast_section(results: dict) -> str:
    labels = (
        ("hybrid_25_beats_ml", "hybrid_25 beats ML"),
        ("hybrid_50_beats_ml", "hybrid_50 beats ML"),
        ("hybrid_75_beats_ml", "hybrid_75 beats ML"),
        ("ml_beats_every_hybrid", "ML beats every hybrid"),
        ("frequency_beats_every_hybrid", "Frequency beats every hybrid"),
    )
    lines = []
    for split in ("lodo", "lolo"):
        lines.append(f"### {split.upper()}")
        lines.append("")
        for key, title in labels:
            names = results["contrasts"][split][key]
            shown = ", ".join(names) if names else "None"
            lines.append(f"- {title} ({len(names)}): {shown}")
        lines.append("")
    return "\n".join(lines).rstrip()


def _improvement_paragraph(results: dict) -> str:
    decision = results["decision"]
    best = decision["best_hybrid"]
    parts = []
    for split in ("lodo", "lolo"):
        ml = results[split]["policies"]["ml_adaptive"]
        row = results[split]["policies"][best]
        freq = results[split]["policies"]["frequency_adaptive"]
        parts.append(
            f"On {split.upper()}, `{best}` patterns to 50% is {_fmt(row['patterns_to_50pct'], 2)} against ML Adaptive "
            f"{_fmt(ml['patterns_to_50pct'], 2)} and Frequency Adaptive {_fmt(freq['patterns_to_50pct'], 2)}. "
            f"P@10 is {_fmt(row['precision_at_10'], 3)} against ML {_fmt(ml['precision_at_10'], 3)}. "
            f"P@20 is {_fmt(row['precision_at_20'], 3)} against ML {_fmt(ml['precision_at_20'], 3)}. "
            f"Mean rank is {_fmt(row['mean_rank'], 2)} against ML {_fmt(ml['mean_rank'], 2)}. "
            f"Patterns to 75% is {_fmt(row['patterns_to_75pct'], 2)} against ML {_fmt(ml['patterns_to_75pct'], 2)}. "
            f"P@5 is {_fmt(row['precision_at_5'], 3)} against ML {_fmt(ml['precision_at_5'], 3)}, and MRR is "
            f"{_fmt(row['mrr'], 3)} against ML {_fmt(ml['mrr'], 3)}."
        )
    return " ".join(parts)


def _magnitude_paragraph(results: dict) -> str:
    decision = results["decision"]
    name = decision["best_hybrid"]
    sentences = []
    for split in ("lodo", "lolo"):
        best = results[split]["policies"][name]
        ml = results[split]["policies"]["ml_adaptive"]
        delta = ml["patterns_to_50pct"] - best["patterns_to_50pct"]
        pair = results[split]["versus_ml_adaptive"][name]
        if delta <= 0:
            movement = f"On {split.upper()}, `{name}` does not reduce patterns to 50% relative to ML Adaptive."
        elif delta < 2.0:
            movement = (
                f"On {split.upper()}, `{name}` reduces patterns to 50% by {delta:.2f} patterns. "
                "On 200 patterns that is a small shift, and it counts only if the other primary metrics move with it."
            )
        else:
            movement = (
                f"On {split.upper()}, `{name}` reduces patterns to 50% by {delta:.2f} patterns. "
                "That still has to hold across dies and across the other primary metrics."
            )
        sentences.append(
            f"{movement} Paired {split.upper()} result against ML Adaptive: "
            f"{pair['wins']} wins, {pair['ties']} ties, {pair['losses']} losses."
        )
    return " ".join(sentences)


def _fmt(value, digits: int) -> str:
    if value is None:
        return ""
    return f"{float(value):.{digits}f}"


_PER_DIE_FIELDS = (
    "split",
    "lot_id",
    "die_id",
    "policy",
    "rf_weight",
    "frequency_weight",
    "structured_failures",
    *METRIC_FIELDS,
)
_PREDICTION_FIELDS = (
    "split",
    "lot_id",
    "die_id",
    "policy",
    "rf_weight",
    "frequency_weight",
    "step",
    "pattern_id",
    "agent_score",
    "observation",
    "cumulative_structured_failures",
)
_SUMMARY_FIELDS = (
    "split",
    "policy",
    "rf_weight",
    "frequency_weight",
    "positive_dies",
    *METRIC_FIELDS,
    "patterns_to_50pct_std",
    "patterns_to_50pct_min",
    "patterns_to_50pct_max",
)


def _summary_rows(results: dict) -> list[dict]:
    rows = []
    for split in ("lodo", "lolo"):
        for name, alpha in POLICIES:
            metrics = results[split]["policies"][name]
            spread = results[split]["dispersion"][name]["patterns_to_50pct"]
            rows.append(
                {
                    "split": split,
                    "policy": name,
                    "rf_weight": alpha,
                    "frequency_weight": 1.0 - alpha,
                    "positive_dies": results[split]["positive_dies"],
                    **{field: metrics[field] for field in METRIC_FIELDS},
                    "patterns_to_50pct_std": spread["std"],
                    "patterns_to_50pct_min": spread["min"],
                    "patterns_to_50pct_max": spread["max"],
                }
            )
    return rows


def _write_csv(path: Path, rows: list[dict], fields: tuple[str, ...]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fields), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: "" if row.get(field) is None else row.get(field) for field in fields})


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
        "phase10_end_to_end_*",
        "phase10_policy_*",
        "phase10_rf_audit_*",
    ):
        paths.extend(reports.glob(pattern))
    for relative in (
        "docs/PHASE9_API_ARCHITECTURE.md",
        "docs/PHASE9_POLICY_SELECTION.md",
        "docs/PHASE10_END_TO_END_VALIDATION.md",
        "docs/PHASE10_RF_EXPLAINABILITY_AUDIT.md",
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
