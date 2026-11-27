"""Leave-one-die-out and leave-one-lot-out comparison of the corrected policy.

The historical-frequency policy is the recommendation contract. Random forest
plus Naive Bayes is refit as a baseline and is not renamed. This module writes
new artifacts and does not touch Phase 5 or Phase 7 reports.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np

from evaluation.phase7_online import EVALUATION_SEED, _flatten, _mean_cumulative_counts, _packaged, _random_slots
from ml.phase3_data import N_PATTERNS, Catalog, load_catalog, project_root
from ml.phase3_eval import lodo_partitions, lolo_partitions
from recommendation.frequency_policy import (
    POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES,
    POLICY_RANDOM_FOREST_NAIVE_BAYES,
    clip_frequency_prior,
    frequency_sort_order,
    structured_failure_count_and_rate,
)
from recommendation.phase4_engine import rank_patterns, remaining_rank_changes
from recommendation.phase4_eval import record_from_slots
from recommendation.recommender import (
    AdaptivePatternAgent,
    forest_naive_bayes_history,
    frequency_naive_bayes_history,
)
from recommendation.phase4_relationships import PROBABILITY_CLIP

ARCHIVED_RF_NB_PATTERNS_TO_50 = 53.89
METHODS = (
    "sequential",
    "random",
    "historical_frequency_static",
    "random_forest_static",
    "historical_frequency_naive_bayes",
    "random_forest_naive_bayes",
)


def run_scoring_correction(root: Path | None = None) -> dict:
    base = root or project_root()
    catalog = load_catalog(base)
    print("scoring correction: leave-one-die-out", flush=True)
    lodo = _evaluate_split(catalog, "lodo")
    print("scoring correction: leave-one-lot-out", flush=True)
    lolo = _evaluate_split(catalog, "lolo")
    payload = {
        "dataset": "synthetic",
        "contract": (
            "Initial priority is historical structured-failure frequency. "
            "The adaptive score is sigmoid(logit(clipped rate) + current-die likelihood ratio)."
        ),
        "prior_probability": (
            f"clip(historical_structured_failure_rate, {PROBABILITY_CLIP}, {1.0 - PROBABILITY_CLIP})"
        ),
        "initial_order": [
            "historical_structured_failure_rate descending",
            "historical_structured_failure_count descending",
            "pattern_id ascending",
        ],
        "archived_phase7_random_forest_naive_bayes_patterns_to_50pct": ARCHIVED_RF_NB_PATTERNS_TO_50,
        "lodo": _split_payload(lodo),
        "lolo": _split_payload(lolo),
        "leakage_checks_passed": True,
    }
    payload["answers"] = _answers(payload)
    _write_outputs(base, payload, lodo["per_die"] + lolo["per_die"], lodo["predictions"] + lolo["predictions"])
    print(
        "scoring correction frequency+NB patterns_to_50",
        payload["lodo"]["methods"]["historical_frequency_naive_bayes"]["patterns_to_50pct"],
        "rf+NB",
        payload["lodo"]["methods"]["random_forest_naive_bayes"]["patterns_to_50pct"],
        flush=True,
    )
    return payload


def _evaluate_split(catalog: Catalog, split: str) -> dict:
    slots = {method: [None] * catalog.n_dies for method in METHODS}
    per_die: list[dict] = []
    predictions: list[dict] = []
    if split == "lodo":
        folds = [(die, [die], history) for die, history in lodo_partitions(catalog)]
    elif split == "lolo":
        folds = lolo_partitions(catalog)
    else:
        raise ValueError(split)
    for _name, held, history in folds:
        _assert_held_out(catalog, held, history)
        if split == "lodo":
            frequency_history = frequency_naive_bayes_history(catalog, holdout_index=held[0])
            forest_history = forest_naive_bayes_history(catalog, holdout_index=held[0])
        else:
            frequency_history = frequency_naive_bayes_history(catalog, history_indices=history)
            forest_history = forest_naive_bayes_history(
                catalog,
                history_indices=history,
                lot_directory=catalog.lot_directory[held[0]],
                include_same_lot=False,
            )
        _assert_history_arrays(catalog, history, frequency_history, forest_history)
        count, rate = structured_failure_count_and_rate(catalog.label[np.asarray(history, dtype=int)])
        frequency_static = frequency_sort_order(count, rate)
        if frequency_static != rank_patterns(frequency_history.prior, list(range(1, N_PATTERNS + 1))):
            raise AssertionError("frequency prior ranking left the historical frequency order")
        forest_static = rank_patterns(forest_history.prior, list(range(1, N_PATTERNS + 1)))
        for die in held:
            labels = catalog.label[die].astype(int)
            compare = ["FAIL" if catalog.fail_records[die, slot] > 0 else "PASS" for slot in range(N_PATTERNS)]
            sequential = list(range(1, N_PATTERNS + 1))
            random_ids = [slot + 1 for slot in _random_slots(die, EVALUATION_SEED)]
            frequency_session = _execute_agent(
                AdaptivePatternAgent(frequency_history, policy=POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES),
                catalog,
                die,
                compare,
                labels,
                frequency_static,
                split,
                "historical_frequency_naive_bayes",
            )
            forest_session = _execute_agent(
                AdaptivePatternAgent(forest_history, policy=POLICY_RANDOM_FOREST_NAIVE_BAYES),
                catalog,
                die,
                compare,
                labels,
                forest_static,
                split,
                "random_forest_naive_bayes",
            )
            orders = {
                "sequential": sequential,
                "random": random_ids,
                "historical_frequency_static": frequency_static,
                "random_forest_static": forest_static,
                "historical_frequency_naive_bayes": frequency_session["pattern_ids"],
                "random_forest_naive_bayes": forest_session["pattern_ids"],
            }
            priors = {
                "historical_frequency_static": frequency_history.prior,
                "random_forest_static": forest_history.prior,
            }
            for method, order in orders.items():
                slots[method][die] = [pattern_id - 1 for pattern_id in order]
                predictions.extend(
                    _fixed_rows(
                        split,
                        die,
                        catalog,
                        method,
                        order,
                        labels,
                        compare,
                        priors.get(method),
                        frequency_session if method == "historical_frequency_naive_bayes" else None,
                        forest_session if method == "random_forest_naive_bayes" else None,
                    )
                )
            per_die.append(
                _die_row(
                    split,
                    die,
                    catalog,
                    len(history),
                    labels,
                    orders,
                    frequency_session,
                    forest_session,
                    random_ids,
                    sequential,
                )
            )
            print(
                f"scoring correction {split} {catalog.lot_key[die]} {catalog.die_key[die]} "
                f"frequency_nb_to_50 {per_die[-1]['historical_frequency_naive_bayes_patterns_to_50pct']} "
                f"rf_nb_to_50 {per_die[-1]['random_forest_naive_bayes_patterns_to_50pct']}",
                flush=True,
            )
    if any(item is None for method in METHODS for item in slots[method]):
        raise AssertionError("a die was left without an execution order")
    curves = {method: _mean_cumulative_counts(catalog, slots[method]) for method in METHODS}
    methods = {method: _packaged(catalog, slots[method]) for method in METHODS}
    return {
        "methods": methods,
        "curves": curves,
        "per_die": per_die,
        "predictions": predictions,
        "adaptation": {
            "historical_frequency_naive_bayes": _adaptation_summary(per_die, "frequency"),
            "random_forest_naive_bayes": _adaptation_summary(per_die, "forest"),
        },
        "paired": {
            "frequency_nb_vs_rf_nb": _tally(per_die, "historical_frequency_naive_bayes", "random_forest_naive_bayes"),
            "frequency_nb_vs_frequency_static": _tally(
                per_die, "historical_frequency_naive_bayes", "historical_frequency_static"
            ),
            "frequency_nb_vs_random": _tally(per_die, "historical_frequency_naive_bayes", "random"),
            "frequency_nb_vs_sequential": _tally(per_die, "historical_frequency_naive_bayes", "sequential"),
        },
    }


def _assert_held_out(catalog: Catalog, held: list[int], history: list[int]) -> None:
    if not held or not history:
        raise AssertionError("a fold needs held-out dies and history dies")
    if set(held) & set(history):
        raise AssertionError("a held-out die is inside the history index")
    if set(held) | set(history) != set(range(catalog.n_dies)):
        raise AssertionError("fold indexes do not cover the catalog")


def _assert_history_arrays(catalog: Catalog, history: list[int], frequency_history, forest_history) -> None:
    rows = np.asarray(history, dtype=int)
    expected = catalog.label[rows].astype(np.float64)
    if frequency_history.relationship.structured_labels.shape[0] != len(history):
        raise AssertionError("frequency relationship row count is not the history size")
    if forest_history.relationship.structured_labels.shape[0] != len(history):
        raise AssertionError("forest relationship row count is not the history size")
    if not np.array_equal(frequency_history.relationship.structured_labels, expected):
        raise AssertionError("frequency relationship labels are not the history labels")
    if not np.array_equal(forest_history.relationship.structured_labels, expected):
        raise AssertionError("forest relationship labels are not the history labels")
    count, rate = structured_failure_count_and_rate(expected)
    if not np.allclose(frequency_history.prior, clip_frequency_prior(rate)):
        raise AssertionError("frequency prior is not the clipped historical rate")
    if not np.allclose(rate, count / len(history)):
        raise AssertionError("historical rate denominator is not the history size")


def _execute_agent(agent, catalog: Catalog, die: int, compare: list[str], labels: np.ndarray, static_order: list[int], split: str, method: str) -> dict:
    count = len(compare)
    agent.start_new_die(catalog.die_key[die], catalog.lot_key[die])
    recommendation = agent.recommend_next(top_n=count)
    pattern_ids: list[int] = []
    steps: list[dict] = []
    structured_found = 0
    first_divergence = None
    different_from_static = 0
    steps_with_remaining = 0
    steps_with_rank_change = 0
    patterns_compared = 0
    patterns_whose_rank_changed = 0
    abs_rank_delta_sum = 0.0
    for step in range(1, count + 1):
        ranking_before = [pattern_id for pattern_id, _score, _rank in recommendation.top_patterns]
        selected = recommendation.pattern_id
        if ranking_before[0] != selected:
            raise AssertionError("the public ranking does not start with the recommended pattern")
        if step == 1 and recommendation.source != "static_prior":
            raise AssertionError("the first recommendation used current-die evidence")
        if step == 1 and selected != static_order[0]:
            raise AssertionError("the first recommendation is not the static top pattern")
        if selected != static_order[step - 1]:
            different_from_static += 1
            if first_divergence is None:
                first_divergence = step
        result = compare[selected - 1]
        agent.observe(selected, result)
        structured_found += int(labels[selected - 1])
        pattern_ids.append(selected)
        steps.append(
            {
                "split": split,
                "fold": die,
                "lot_id": catalog.lot_key[die],
                "die_id": catalog.die_key[die],
                "method": method,
                "step": step,
                "pattern_id": selected,
                "score": float(recommendation.score),
                "observation": result,
                "cumulative_structured_failures": structured_found,
            }
        )
        if agent.state.number_remaining == 0:
            break
        recommendation = agent.recommend_next(top_n=count)
        ranking_after = [pattern_id for pattern_id, _score, _rank in recommendation.top_patterns]
        movement = remaining_rank_changes(ranking_before, ranking_after, selected)
        steps_with_remaining += 1
        changed = 0
        for _pattern_id, _previous, _new_rank, delta in movement:
            patterns_compared += 1
            if delta != 0:
                changed += 1
                abs_rank_delta_sum += abs(delta)
        patterns_whose_rank_changed += changed
        if changed:
            steps_with_rank_change += 1
    if len(set(pattern_ids)) != count:
        raise AssertionError("a pattern was recommended more than once")
    return {
        "pattern_ids": pattern_ids,
        "steps": steps,
        "first_divergence_step": first_divergence,
        "recommendations_different_from_static": different_from_static,
        "steps_with_remaining": steps_with_remaining,
        "steps_with_rank_change": steps_with_rank_change,
        "patterns_compared": patterns_compared,
        "patterns_whose_rank_changed": patterns_whose_rank_changed,
        "abs_rank_delta_sum": abs_rank_delta_sum,
        "ranking_change_rate": _rate(steps_with_rank_change, steps_with_remaining),
        "average_rank_movement": _rate(abs_rank_delta_sum, patterns_compared),
        "average_patterns_whose_rank_changed": _rate(patterns_whose_rank_changed, steps_with_remaining),
        "fraction_of_steps_beyond_removal": _rate(different_from_static, count - 1),
    }


def _fixed_rows(split, die, catalog, method, order, labels, compare, prior, frequency_session, forest_session) -> list[dict]:
    if method == "historical_frequency_naive_bayes":
        return frequency_session["steps"]
    if method == "random_forest_naive_bayes":
        return forest_session["steps"]
    found = 0
    rows = []
    for step, pattern_id in enumerate(order, start=1):
        found += int(labels[pattern_id - 1])
        rows.append(
            {
                "split": split,
                "fold": die,
                "lot_id": catalog.lot_key[die],
                "die_id": catalog.die_key[die],
                "method": method,
                "step": step,
                "pattern_id": pattern_id,
                "score": "" if prior is None else float(prior[pattern_id - 1]),
                "observation": compare[pattern_id - 1],
                "cumulative_structured_failures": found,
            }
        )
    return rows


def _die_row(split, die, catalog, history_dies, labels, orders, frequency_session, forest_session, random_ids, sequential) -> dict:
    metrics = {
        method: _flatten(record_from_slots(labels, [pattern_id - 1 for pattern_id in order]))
        for method, order in orders.items()
    }
    row = {
        "split": split,
        "fold": die,
        "lot_id": catalog.lot_key[die],
        "die_id": catalog.die_key[die],
        "history_dies": history_dies,
        "positives": int(labels.sum()),
        "frequency_first_divergence_step": frequency_session["first_divergence_step"],
        "frequency_relative_ranking_changes": frequency_session["steps_with_rank_change"],
        "frequency_ranking_change_rate": frequency_session["ranking_change_rate"],
        "frequency_average_rank_movement": frequency_session["average_rank_movement"],
        "frequency_average_patterns_whose_rank_changed": frequency_session["average_patterns_whose_rank_changed"],
        "frequency_fraction_of_steps_beyond_removal": frequency_session["fraction_of_steps_beyond_removal"],
        "forest_first_divergence_step": forest_session["first_divergence_step"],
        "forest_relative_ranking_changes": forest_session["steps_with_rank_change"],
        "forest_ranking_change_rate": forest_session["ranking_change_rate"],
        "forest_average_rank_movement": forest_session["average_rank_movement"],
        "forest_average_patterns_whose_rank_changed": forest_session["average_patterns_whose_rank_changed"],
        "forest_fraction_of_steps_beyond_removal": forest_session["fraction_of_steps_beyond_removal"],
    }
    for method in METHODS:
        row[f"{method}_patterns_to_50pct"] = metrics[method]["patterns_to_50pct"]
        for field in (
            "precision_at_5",
            "precision_at_10",
            "precision_at_20",
            "recall_at_5",
            "recall_at_10",
            "recall_at_20",
            "mean_rank",
            "mrr",
            "patterns_to_25pct",
            "patterns_to_75pct",
            "patterns_to_90pct",
            "patterns_to_100pct",
        ):
            row[f"{method}_{field}"] = metrics[method][field]
    row["frequency_nb_better_than_rf_nb"] = _strictly_fewer(
        metrics["historical_frequency_naive_bayes"]["patterns_to_50pct"],
        metrics["random_forest_naive_bayes"]["patterns_to_50pct"],
    )
    row["frequency_nb_better_than_frequency_static"] = _strictly_fewer(
        metrics["historical_frequency_naive_bayes"]["patterns_to_50pct"],
        metrics["historical_frequency_static"]["patterns_to_50pct"],
    )
    row["frequency_nb_better_than_random"] = _strictly_fewer(
        metrics["historical_frequency_naive_bayes"]["patterns_to_50pct"],
        metrics["random"]["patterns_to_50pct"],
    )
    row["frequency_nb_better_than_sequential"] = _strictly_fewer(
        metrics["historical_frequency_naive_bayes"]["patterns_to_50pct"],
        metrics["sequential"]["patterns_to_50pct"],
    )
    if random_ids[0] == sequential[0] and len(random_ids) != len(sequential):
        raise AssertionError("baseline orders were not built")
    return row


def _adaptation_summary(per_die: list[dict], prefix: str) -> dict:
    return {
        "dies": len(per_die),
        "dies_with_relative_ranking_change": sum(row[f"{prefix}_relative_ranking_changes"] > 0 for row in per_die),
        "mean_ranking_change_rate": _mean(per_die, f"{prefix}_ranking_change_rate"),
        "mean_average_rank_movement": _mean(per_die, f"{prefix}_average_rank_movement"),
        "mean_patterns_whose_rank_changed": _mean(per_die, f"{prefix}_average_patterns_whose_rank_changed"),
        "mean_fraction_of_steps_beyond_removal": _mean(per_die, f"{prefix}_fraction_of_steps_beyond_removal"),
        "dies_that_diverge_from_static": sum(row[f"{prefix}_first_divergence_step"] is not None for row in per_die),
        "mean_first_divergence_step": _mean(
            [row for row in per_die if row[f"{prefix}_first_divergence_step"] is not None],
            f"{prefix}_first_divergence_step",
        ),
    }


def _tally(per_die: list[dict], left: str, right: str) -> dict:
    fewer = tied = more = skipped = 0
    for row in per_die:
        outcome = _strictly_fewer(row[f"{left}_patterns_to_50pct"], row[f"{right}_patterns_to_50pct"])
        if outcome is None:
            skipped += 1
        elif outcome is True:
            fewer += 1
        elif row[f"{left}_patterns_to_50pct"] == row[f"{right}_patterns_to_50pct"]:
            tied += 1
        else:
            more += 1
    return {
        "dies_with_a_patterns_to_50_value": fewer + tied + more,
        "frequency_nb_fewer_patterns_to_50": fewer,
        "tied": tied,
        "frequency_nb_more_patterns_to_50": more,
        "dies_without_structured_failures": skipped,
    }


def _strictly_fewer(left, right):
    if left is None or right is None:
        return None
    return bool(left < right)


def _rate(numerator, denominator):
    if not denominator:
        return None
    return float(numerator) / float(denominator)


def _mean(rows: list[dict], key: str):
    values = [row[key] for row in rows if row.get(key) is not None]
    if not values:
        return None
    return float(np.mean(np.asarray(values, dtype=np.float64)))


def _split_payload(split: dict) -> dict:
    return {
        "methods": split["methods"],
        "adaptation": split["adaptation"],
        "paired_patterns_to_50": split["paired"],
        "cumulative_at_50": {method: float(split["curves"][method][49]) for method in METHODS},
        "cumulative_structured_failures_by_step": {
            method: [float(value) for value in split["curves"][method]] for method in METHODS
        },
    }


def _answers(payload: dict) -> list[str]:
    lodo = payload["lodo"]["methods"]
    frequency = lodo["historical_frequency_naive_bayes"]
    forest = lodo["random_forest_naive_bayes"]
    paired = payload["lodo"]["paired_patterns_to_50"]["frequency_nb_vs_rf_nb"]
    adaptation = payload["lodo"]["adaptation"]["historical_frequency_naive_bayes"]
    return [
        (
            "On this synthetic dataset, the initial ranking of historical_frequency_naive_bayes is the historical "
            "structured-failure rate, then the count, then the smaller pattern id. A higher rate has the higher initial priority."
        ),
        (
            f"On this synthetic dataset, leave-one-die-out historical frequency + Naive Bayes reaches patterns-to-50% "
            f"{_fmt(frequency['patterns_to_50pct'])}. The recomputed random forest + Naive Bayes baseline reaches "
            f"{_fmt(forest['patterns_to_50pct'])}. The archived Phase 7 figure for the old policy is "
            f"{ARCHIVED_RF_NB_PATTERNS_TO_50}."
        ),
        (
            f"On this synthetic dataset, historical frequency + Naive Bayes uses fewer patterns to reach 50% than "
            f"random forest + Naive Bayes on {paired['frequency_nb_fewer_patterns_to_50']} positive dies, "
            f"ties on {paired['tied']}, and uses more on {paired['frequency_nb_more_patterns_to_50']}."
        ),
        (
            f"On this synthetic dataset, the frequency policy changes at least one remaining pattern's relative rank on "
            f"{adaptation['dies_with_relative_ranking_change']} of {adaptation['dies']} leave-one-die-out dies. "
            f"The mean ranking-change rate is {_fmt(adaptation['mean_ranking_change_rate'])}."
        ),
        (
            "History for every fold excludes the held-out die, and leave-one-lot-out history excludes the held-out lot. "
            "The frequency prior and the likelihood tables are rebuilt from that history."
        ),
        (
            "These figures describe the project's synthetic dataset. They are not a measured reduction in production "
            "semiconductor test time."
        ),
    ]


def _write_outputs(base: Path, payload: dict, per_die: list[dict], predictions: list[dict]) -> None:
    report_dir = base / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "scoring_correction_results.json").write_text(
        json.dumps(_json_ready(payload), indent=2),
        encoding="utf-8",
    )
    per_die_fields = list(per_die[0].keys())
    _write_csv(report_dir / "scoring_correction_per_die.csv", per_die, per_die_fields)
    prediction_fields = [
        "split",
        "fold",
        "lot_id",
        "die_id",
        "method",
        "step",
        "pattern_id",
        "score",
        "observation",
        "cumulative_structured_failures",
    ]
    _write_csv(report_dir / "scoring_correction_predictions.csv", predictions, prediction_fields)
    text = _render(payload)
    (report_dir / "scoring_correction_report.md").write_text(text, encoding="utf-8")
    (base / "docs" / "SCORING_POLICY_CORRECTION.md").write_text(_policy_document(text), encoding="utf-8")


def _policy_document(results: str) -> str:
    return "\n".join(
        [
            "# Scoring policy correction",
            "",
            "This correction changes the recommendation contract. It does not replace the random-forest implementation.",
            "",
            "The requirement is that patterns which have failed more frequently are prioritized first. Frequency means historical `structured_pattern_failure`: the pattern id is present in `failed_patterns` on a history die. Compare mismatches are not the initial ranking key.",
            "",
            "## Policies",
            "",
            "| Policy | Initial ranking | After a PASS or FAIL |",
            "|---|---|---|",
            "| `historical_frequency_naive_bayes` | Historical structured-failure rate, then count, then smaller pattern id | Naive Bayes update of that frequency prior |",
            "| `random_forest_naive_bayes` | Existing random-forest probability | Naive Bayes update of that forest probability |",
            "",
            "`historical_frequency_naive_bayes` is the default of `prepare_adaptive_history` and of a frequency history passed to `AdaptivePatternAgent`. `random_forest_naive_bayes` remains available through `forest_naive_bayes_history`. The dashboard still builds that forest history. This correction does not change the dashboard.",
            "",
            "## Historical rate",
            "",
            "For pattern i and an explicit history set H that does not contain the die being scored:",
            "",
            "```text",
            "count_i = number of dies in H whose structured label for i is 1",
            "rate_i = count_i / |H|",
            "```",
            "",
            "Leave-one-die-out uses the other 53 dies, so the denominator is 53. Leave-one-lot-out uses only dies from the other lots, and the denominator is that history size. The same history builds the Laplace likelihood tables.",
            "",
            "## Initial order",
            "",
            "Before any current-die observation the order is:",
            "",
            "1. `historical_structured_failure_rate` descending",
            "2. `historical_structured_failure_count` descending",
            "3. `pattern_id` ascending",
            "",
            "Inside one fold the count is the rate times |H|, so the count key does not change the order. It is part of the contract. The random-forest probability, compare-mismatch frequency, filename class, held-out ground truth, and current-die vector overlap are not initial ranking keys.",
            "",
            "## Probability prior and adaptive update",
            "",
            "The existing `logit` clips its input to `[PROBABILITY_CLIP, 1 - PROBABILITY_CLIP]`, with `PROBABILITY_CLIP = 1e-4`. The frequency prior applies that same clip and no other smoothing:",
            "",
            "```text",
            "prior_i = clip(rate_i, 1e-4, 1 - 1e-4)",
            "adaptive_log_odds_i = logit(prior_i) + sum of observation likelihood ratios",
            "adaptive_score_i = sigmoid(adaptive_log_odds_i)",
            "```",
            "",
            "A rate of 0 becomes 1e-4, so `logit` stays finite. On this catalog the smallest positive leave-one-die-out rate is 1/53, which is above 1e-4, so every positive rate keeps its order. Patterns with equal clipped priors tie, and the smaller pattern id comes first. That matches the count tie-break because those patterns also share a count.",
            "",
            "With no observations, the displayed score is the clipped rate and the ranking value is that same number. After an observation, ranking uses the log-odds. PASS and FAIL use the existing separate likelihood-ratio tables. Those tables are conditioned on the candidate's historical structured label and are fit only on history dies. Several observations add in log-odds. The history Bayesian model average and vector overlap stay out of the ranking value.",
            "",
            "The update can move a lower-rate pattern ahead of a higher-rate pattern. Removing the executed pattern from a frozen list is not this update.",
            "",
            "## Results on this synthetic dataset",
            "",
            results,
            "",
        ]
    )


def _render(payload: dict) -> str:
    lines = [
        "# Scoring correction results",
        "",
        "On this synthetic dataset, these figures compare the corrected frequency policy with the preserved baselines. They are not a measured reduction in production semiconductor test time.",
        "",
        "The archived Phase 7 random forest + Naive Bayes patterns-to-50% figure is 53.89. That number belongs to the old policy. The random forest + Naive Bayes column below is a fresh run of that same policy.",
        "",
        "Leave-one-die-out forest features include same-lot history, which is the Phase 7 setup. Leave-one-lot-out forest features omit same-lot columns, which is the Phase 4 setup for that split, because the held-out lot contributes no same-lot history.",
        "",
        "## Answers",
        "",
    ]
    for index, answer in enumerate(payload["answers"], start=1):
        lines.append(f"{index}. {answer}")
        lines.append("")
    for split in ("lodo", "lolo"):
        lines.extend(
            [
                f"## {split.upper()} metrics",
                "",
                "Metrics are macro averages on dies with at least one structured failure. Patterns-to-50% is the mean number of executed patterns required to reach half of those failures.",
                "",
                "| method | P@5 | P@10 | P@20 | R@5 | R@10 | R@20 | mean rank | MRR | to 25% | to 50% | to 75% | to 90% | to 100% |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for method in METHODS:
            row = payload[split]["methods"][method]
            lines.append(
                "| "
                + " | ".join(
                    [
                        method,
                        _fmt(row["precision_at_5"], 3),
                        _fmt(row["precision_at_10"], 3),
                        _fmt(row["precision_at_20"], 3),
                        _fmt(row["recall_at_5"], 3),
                        _fmt(row["recall_at_10"], 3),
                        _fmt(row["recall_at_20"], 3),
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
        lines.extend(["", "### Patterns to 50% comparisons", ""])
        for name, tally in payload[split]["paired_patterns_to_50"].items():
            lines.append(
                f"- {name}: fewer {tally['frequency_nb_fewer_patterns_to_50']}, "
                f"tied {tally['tied']}, more {tally['frequency_nb_more_patterns_to_50']}, "
                f"dies without structured failures {tally['dies_without_structured_failures']}"
            )
        lines.extend(["", "### Adaptation", ""])
        for name, summary in payload[split]["adaptation"].items():
            lines.append(
                f"- {name}: dies with a relative rank change {summary['dies_with_relative_ranking_change']} of {summary['dies']}; "
                f"mean ranking-change rate {_fmt(summary['mean_ranking_change_rate'])}; "
                f"mean absolute rank movement {_fmt(summary['mean_average_rank_movement'])}; "
                f"mean patterns whose rank changed {_fmt(summary['mean_patterns_whose_rank_changed'])}; "
                f"mean fraction of steps beyond static removal {_fmt(summary['mean_fraction_of_steps_beyond_removal'])}; "
                f"dies that leave the static order {summary['dies_that_diverge_from_static']}; "
                f"mean first divergence step {_fmt(summary['mean_first_divergence_step'])}"
            )
        lines.extend(["", "### Mean structured failures by step 50", ""])
        for method, value in payload[split]["cumulative_at_50"].items():
            lines.append(f"- {method}: {_fmt(value)}")
        lines.append("")
    lines.extend(
        [
            "## Artifacts",
            "",
            "- `reports/scoring_correction_results.json`",
            "- `reports/scoring_correction_report.md`",
            "- `reports/scoring_correction_per_die.csv`",
            "- `reports/scoring_correction_predictions.csv`",
            "- `docs/SCORING_POLICY_CORRECTION.md`",
            "",
            "Phase 5 and Phase 7 report files were not overwritten.",
            "",
        ]
    )
    return "\n".join(lines)


def _fmt(value, digits: int = 4) -> str:
    if value is None:
        return ""
    return f"{float(value):.{digits}f}"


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


def _write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})
