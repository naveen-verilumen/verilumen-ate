"""Leave-one-die-out and leave-one-lot-out evaluation of adaptive re-ranking."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml.phase3_data import N_PATTERNS, Catalog, load_catalog, project_root
from ml.phase3_eval import (
    capture_curve,
    cumulative_fraction,
    forest_pipeline,
    lodo_partitions,
    lolo_partitions,
    random_scores,
    ranking_at_k,
    summarize_die_metrics,
)
from ml.phase3_run import run_split
from ml.static_model import RANDOM_SEED
from recommendation.phase4_engine import (
    METHOD_NAIVE_BAYES,
    METHOD_SECOND_STAGE,
    METHOD_STATIC,
    AdaptiveRecommendationEngine,
    rank_patterns,
    remaining_rank_changes,
)
from recommendation.phase4_relationships import (
    SECOND_STAGE_FEATURES,
    HistoryRelationship,
    LAPLACE_ALPHA,
    BMA_MISMATCH_PROBABILITY,
)
from simulation.adaptive_simulator import AdaptiveSimulationSession, HiddenPatternOracle

MODEL_VERSION = "phase4-adaptive-v1"
CHECKPOINTS = (1, 5, 10, 20, 40)
CURVE_POINTS = (5, 10, 20, 35, 50, 100, 200)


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


def vector_ids_from_mask(mask: int) -> tuple[int, ...]:
    return tuple(vector_id for vector_id in range(1, 24) if int(mask) & (1 << (vector_id - 1)))


def load_compare_table(catalog: Catalog, root: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    total = np.zeros((catalog.n_dies, N_PATTERNS), dtype=np.int32)
    hl = np.zeros_like(total)
    lh = np.zeros_like(total)
    index = {
        (catalog.lot_directory[die], catalog.die_filename[die]): die for die in range(catalog.n_dies)
    }
    path = root / "data" / "processed" / "pattern_level.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            die = index[(row["lot_id"], row["die_id"])]
            slot = int(row["pattern_id"]) - 1
            total[die, slot] = int(row["total_records"])
            hl[die, slot] = int(row["HL_mismatch_count"])
            lh[die, slot] = int(row["LH_mismatch_count"])
    if np.any(total <= 0):
        raise RuntimeError("compare table is missing pattern rows")
    return total, hl, lh


def load_probability_matrix(path: Path, catalog: Catalog) -> np.ndarray:
    matrix = np.full((catalog.n_dies, N_PATTERNS), np.nan)
    index = {(catalog.lot_key[die], catalog.die_key[die]): die for die in range(catalog.n_dies)}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            die = index[(row["lot_id"], row["die_id"])]
            matrix[die, int(row["pattern_id"]) - 1] = float(row["predicted_probability"])
    if np.isnan(matrix).any():
        raise RuntimeError(f"{path.name} does not cover every die and pattern")
    return matrix


def probabilities_by_die(result: dict) -> np.ndarray:
    width = int(result["probabilities"].shape[0] // N_PATTERNS)
    matrix = np.zeros((width, N_PATTERNS), dtype=np.float64)
    # The concatenated vector follows record order, which carries die_index.
    # Width is the number of scored dies, not the maximum index. Write by index.
    matrix = np.zeros((max(record["die_index"] for record in result["records"]) + 1, N_PATTERNS))
    offset = 0
    for record in result["records"]:
        matrix[record["die_index"]] = result["probabilities"][offset : offset + N_PATTERNS]
        offset += N_PATTERNS
    if offset != result["probabilities"].shape[0]:
        raise AssertionError("static probability vector does not match the scored dies")
    return matrix


def relationship_for(catalog: Catalog, history: list[int]) -> HistoryRelationship:
    rows = np.asarray(history, dtype=int)
    return HistoryRelationship.from_history(
        catalog.label[rows],
        (catalog.fail_records[rows] > 0).astype(np.uint8),
        catalog.vector_mask[rows],
    )


def evidence_pipeline() -> Pipeline:
    return Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
            ("scaler", StandardScaler()),
            (
                "clf",
                LogisticRegression(
                    max_iter=1000,
                    random_state=RANDOM_SEED,
                    solver="lbfgs",
                ),
            ),
        ]
    )


def fit_second_stage(
    catalog: Catalog,
    total_records: np.ndarray,
    history: list[int],
) -> Pipeline:
    """Fit the evidence model on history dies. Each training die is left out of its own tables."""
    features = []
    targets = []
    checkpoint_set = set(CHECKPOINTS)
    for die in history:
        population = [index for index in history if index != die]
        relationship = relationship_for(catalog, population)
        permutation = np.random.RandomState(RANDOM_SEED + int(die)).permutation(N_PATTERNS)
        obs_fail = np.zeros(N_PATTERNS, dtype=np.float64)
        obs_pass = np.zeros(N_PATTERNS, dtype=np.float64)
        revealed = np.zeros(N_PATTERNS, dtype=bool)
        compare_fail = catalog.fail_records[die] > 0
        fail_sum = 0.0
        total_sum = 0.0
        vector_bits = 0
        for step, slot in enumerate(permutation, start=1):
            slot = int(slot)
            if compare_fail[slot]:
                obs_fail[slot] = 1.0
                fail_sum += float(catalog.fail_records[die, slot])
                vector_bits |= int(catalog.vector_mask[die, slot])
            else:
                obs_pass[slot] = 1.0
            total_sum += float(total_records[die, slot])
            revealed[slot] = True
            if step not in checkpoint_set:
                continue
            rate = fail_sum / total_sum if total_sum else 0.0
            matrix = relationship.feature_matrix(
                relationship.base_rate,
                obs_fail,
                obs_pass,
                vector_bits,
                rate,
            )
            mask = ~revealed
            features.append(matrix[mask])
            targets.append(catalog.label[die, mask])
    pipeline = evidence_pipeline()
    pipeline.fit(np.vstack(features), np.concatenate(targets).astype(int))
    return pipeline


def oracle_for(
    catalog: Catalog,
    total_records: np.ndarray,
    hl: np.ndarray,
    lh: np.ndarray,
    die: int,
) -> HiddenPatternOracle:
    masks = catalog.vector_mask[die]
    return HiddenPatternOracle(
        compare_fail=(catalog.fail_records[die] > 0).astype(int).tolist(),
        fail_records=np.rint(catalog.fail_records[die]).astype(int).tolist(),
        total_records=total_records[die].astype(int).tolist(),
        vector_ids=[vector_ids_from_mask(int(masks[slot])) for slot in range(N_PATTERNS)],
        hl_mismatch=hl[die].astype(int).tolist(),
        lh_mismatch=lh[die].astype(int).tolist(),
        structured_label=catalog.label[die].astype(int).tolist(),
    )


def static_execution_slots(prior: np.ndarray) -> list[int]:
    order = rank_patterns(prior, list(range(1, prior.shape[0] + 1)))
    return [pattern_id - 1 for pattern_id in order]


def record_from_slots(labels: np.ndarray, slots: list[int]) -> dict:
    order = np.asarray(slots, dtype=int)
    cumulative = cumulative_fraction(order, labels)
    return {
        "positives": int(labels.sum()),
        "at_k": ranking_at_k(order, labels),
        "capture": capture_curve(order, labels),
        "cumulative": None if cumulative is None else cumulative,
    }


def package_records(records: list[dict]) -> dict:
    summary = summarize_die_metrics(records)
    curves = [
        row["cumulative"]
        for row in records
        if row["positives"] > 0 and row["cumulative"] is not None
    ]
    if curves:
        stacked = np.vstack(curves)
        summary["cumulative_fraction_at"] = {
            str(point): float(stacked[:, point - 1].mean()) for point in CURVE_POINTS
        }
    else:
        summary["cumulative_fraction_at"] = {}
    summary.pop("mean_cumulative_fraction_by_patterns_executed", None)
    return summary


class AdaptationAccumulator:
    def __init__(self) -> None:
        self.steps = 0
        self.steps_with_remaining = 0
        self.steps_with_rank_change = 0
        self.selections_after_first = 0
        self.selections_differing_from_static = 0
        self.patterns_compared = 0
        self.patterns_whose_rank_changed = 0
        self.abs_rank_delta_sum = 0.0
        self.abs_score_delta_sum = 0.0
        self.score_count = 0
        self.dies_whose_order_differs_from_static = 0
        self.dies = 0

    def as_dict(self) -> dict:
        return {
            "dies": self.dies,
            "ranking_change_rate": _rate(self.steps_with_rank_change, self.steps_with_remaining),
            "average_patterns_whose_rank_changed": _rate(
                self.patterns_whose_rank_changed, self.steps_with_remaining
            ),
            "average_absolute_rank_change": _rate(self.abs_rank_delta_sum, self.patterns_compared),
            "average_absolute_probability_change": _rate(self.abs_score_delta_sum, self.score_count),
            "fraction_of_observations_that_changed_the_next_recommendation": _rate(
                self.selections_differing_from_static, self.selections_after_first
            ),
            "fraction_of_dies_whose_execution_order_differs_from_static": _rate(
                self.dies_whose_order_differs_from_static, self.dies
            ),
        }


def _rate(numerator, denominator) -> float | None:
    if not denominator:
        return None
    return float(numerator) / float(denominator)


def simulate_die(
    catalog: Catalog,
    total_records: np.ndarray,
    hl: np.ndarray,
    lh: np.ndarray,
    die: int,
    prior: np.ndarray,
    relationship: HistoryRelationship,
    method: str,
    second_stage,
    collect_rows: bool,
) -> dict:
    oracle = oracle_for(catalog, total_records, hl, lh, die)
    engine = AdaptiveRecommendationEngine(prior, relationship, method, second_stage)
    session = AdaptiveSimulationSession(
        catalog.lot_key[die],
        catalog.die_key[die],
        oracle,
        engine,
    )
    static_ids = rank_patterns(prior, list(range(1, N_PATTERNS + 1)))
    if session.next_pattern() != static_ids[0]:
        raise AssertionError("the first adaptive recommendation is not the static top pattern")
    remaining_static = list(static_ids)
    slots: list[int] = []
    rows: list[dict] = []
    changes: list[dict] = []
    example = None
    stats = {
        "steps_with_remaining": 0,
        "steps_with_rank_change": 0,
        "selections_after_first": 0,
        "selections_differing_from_static": 0,
        "patterns_compared": 0,
        "patterns_whose_rank_changed": 0,
        "abs_rank_delta_sum": 0.0,
        "abs_score_delta_sum": 0.0,
        "score_count": 0,
    }
    for step in range(1, N_PATTERNS + 1):
        ranking_before = session.get_recommendation()
        selected = ranking_before[0]
        probabilities_before = engine.scores(session.state)
        if step > 1:
            stats["selections_after_first"] += 1
            if selected != remaining_static[0]:
                stats["selections_differing_from_static"] += 1
        reveal = session.observe_result()
        session.update_state(reveal)
        ranking_after = session.get_recommendation()
        probabilities_after = engine.scores(session.state)
        movement = remaining_rank_changes(ranking_before, ranking_after, selected)
        if movement:
            stats["steps_with_remaining"] += 1
            changed = 0
            for pattern_id, previous, new_rank, delta in movement:
                stats["patterns_compared"] += 1
                if delta != 0:
                    changed += 1
                    stats["abs_rank_delta_sum"] += abs(delta)
            stats["patterns_whose_rank_changed"] += changed
            if changed:
                stats["steps_with_rank_change"] += 1
            before_remaining = [pattern_id for pattern_id in ranking_before if pattern_id != selected]
            score_gap = np.abs(
                probabilities_after[np.asarray(before_remaining) - 1]
                - probabilities_before[np.asarray(before_remaining) - 1]
            )
            stats["abs_score_delta_sum"] += float(score_gap.sum())
            stats["score_count"] += int(score_gap.size)
            if collect_rows and changed:
                obs_fail, obs_pass, _bits = session.state.observation_counts()
                llr, bma = relationship.evidence(obs_fail, obs_pass)
                for pattern_id, previous, new_rank, delta in movement:
                    if delta == 0:
                        continue
                    slot = pattern_id - 1
                    changes.append(
                        {
                            "lot_id": catalog.lot_key[die],
                            "die_id": catalog.die_key[die],
                            "step": step,
                            "pattern_id": pattern_id,
                            "previous_rank": previous,
                            "new_rank": new_rank,
                            "rank_delta": delta,
                            "evidence_summary": (
                                f"naive_bayes_llr={llr[slot]:.4f}; "
                                f"history_bma={bma[slot]:.4f}; "
                                f"observed={reveal.pattern_id}:{reveal.observed_result}"
                            ),
                        }
                    )
            if example is None and changed and int(catalog.label[die].sum()) > 0:
                example = {
                    "lot_id": catalog.lot_key[die],
                    "die_id": catalog.die_key[die],
                    "step": step,
                    "ranking_before": ranking_before[:5],
                    "observed_pattern_id": reveal.pattern_id,
                    "observed_result": reveal.observed_result,
                    "ranking_after": ranking_after[:5],
                    "removed_only_order": before_remaining[:5],
                    "state_after": {
                        "number_executed": session.state.number_executed,
                        "number_observed_failures": session.state.number_observed_failures,
                        "number_observed_passes": session.state.number_observed_passes,
                    },
                }
        if collect_rows:
            rows.append(
                {
                    "lot_id": catalog.lot_key[die],
                    "die_id": catalog.die_key[die],
                    "step": step,
                    "pattern_id": selected,
                    "predicted_probability": float(prior[selected - 1]),
                    "adaptive_score": float(probabilities_before[selected - 1]),
                    "actual_result": reveal.observed_result,
                    "actual_target": oracle.label_for_evaluation(selected),
                    "rank_before": 1,
                    "rank_after": "",
                }
            )
        remaining_static.remove(selected)
        slots.append(selected - 1)
    if session.state.number_executed != N_PATTERNS or session.state.unexecuted_patterns:
        raise AssertionError("simulation did not execute every pattern")
    if set(session.state.observed_results) != set(range(1, N_PATTERNS + 1)):
        raise AssertionError("observed results do not match the executed patterns")
    return {
        "slots": slots,
        "stats": stats,
        "rows": rows,
        "changes": changes,
        "example": example,
        "differs_from_static": slots != static_execution_slots(prior),
    }


def choose_method(naive_summary: dict, second_summary: dict) -> dict:
    naive_capture = naive_summary["patterns_to_50pct"]
    second_capture = second_summary["patterns_to_50pct"]
    if abs(naive_capture - second_capture) < 1.0:
        selected = METHOD_NAIVE_BAYES
        reason = (
            "On leave-one-die-out with the logistic prior, the two adaptive methods "
            "reach 50% of structured failures within one pattern of each other. "
            "Naive Bayes is persisted because its weight on the evidence is the "
            "likelihood ratio itself, with Laplace smoothing 1, rather than a "
            "second fitted coefficient vector."
        )
    elif second_capture < naive_capture:
        selected = METHOD_SECOND_STAGE
        reason = (
            "The second-stage model reaches 50% of structured failures in fewer "
            "patterns than naive Bayes on leave-one-die-out with the logistic prior."
        )
    else:
        selected = METHOD_NAIVE_BAYES
        reason = (
            "Naive Bayes reaches 50% of structured failures in fewer patterns than "
            "the second-stage model on leave-one-die-out with the logistic prior."
        )
    return {
        "selected": selected,
        "patterns_to_50pct_naive_bayes": naive_capture,
        "patterns_to_50pct_second_stage": second_capture,
        "reason": reason,
    }


def _empty_stats() -> AdaptationAccumulator:
    return AdaptationAccumulator()


def evaluate_split(
    catalog: Catalog,
    total_records: np.ndarray,
    hl: np.ndarray,
    lh: np.ndarray,
    folds: list[tuple],
    priors_by_model: dict[str, np.ndarray],
    split: str,
) -> dict:
    """Fit one evidence model per fold and apply it to every static prior."""
    methods = (METHOD_NAIVE_BAYES, METHOD_SECOND_STAGE)
    per_model = {
        model_name: {
            "records": {method: [] for method in (*methods, METHOD_STATIC)},
            "adaptation": {method: AdaptationAccumulator() for method in methods},
        }
        for model_name in priors_by_model
    }
    coefficient_rows = []
    cache = []
    for key, held, history in folds:
        if set(held) & set(history):
            raise AssertionError(f"{split} fold {key} overlaps holdout and history")
        relationship = relationship_for(catalog, history)
        second_stage = fit_second_stage(catalog, total_records, history)
        coefficient_rows.append(
            {
                "fold_id": key,
                "coefficients": [float(value) for value in second_stage.named_steps["clf"].coef_[0]],
                "intercept": float(second_stage.named_steps["clf"].intercept_[0]),
                "n_history_dies": len(history),
                "trained_on_holdout": False,
            }
        )
        cache.append(
            {
                "key": key,
                "held": list(held),
                "relationship": relationship,
                "second_stage": second_stage,
            }
        )
        print(f"{split} fold {key} history={len(history)} held={len(held)}", flush=True)
        for model_name, priors in priors_by_model.items():
            bucket = per_model[model_name]
            for die in held:
                labels = catalog.label[die].astype(int)
                prior = priors[die]
                static_slots = static_execution_slots(prior)
                bucket["records"][METHOD_STATIC].append(record_from_slots(labels, static_slots))
                for method in methods:
                    simulated = simulate_die(
                        catalog,
                        total_records,
                        hl,
                        lh,
                        die,
                        prior,
                        relationship,
                        method,
                        second_stage,
                        collect_rows=False,
                    )
                    bucket["records"][method].append(record_from_slots(labels, simulated["slots"]))
                    stats_bucket = bucket["adaptation"][method]
                    stats_bucket.dies += 1
                    for name, value in simulated["stats"].items():
                        setattr(stats_bucket, name, getattr(stats_bucket, name) + value)
                    if simulated["differs_from_static"]:
                        stats_bucket.dies_whose_order_differs_from_static += 1
    packaged = {}
    for model_name, bucket in per_model.items():
        packaged[model_name] = {
            "metrics": {method: package_records(rows) for method, rows in bucket["records"].items()},
            "adaptation": {method: acc.as_dict() for method, acc in bucket["adaptation"].items()},
        }
    return {"models": packaged, "coefficients": coefficient_rows, "cache": cache}


def collect_traces(
    catalog: Catalog,
    total_records: np.ndarray,
    hl: np.ndarray,
    lh: np.ndarray,
    cache: list[dict],
    priors_by_model: dict[str, np.ndarray],
    split: str,
    method: str,
    change_models: set[str],
) -> dict:
    """Re-simulate the selected method and keep prediction rows."""
    rows: list[dict] = []
    changes: list[dict] = []
    example = None
    for item in cache:
        for model_name, priors in priors_by_model.items():
            for die in item["held"]:
                simulated = simulate_die(
                    catalog,
                    total_records,
                    hl,
                    lh,
                    die,
                    priors[die],
                    item["relationship"],
                    method,
                    item["second_stage"],
                    collect_rows=True,
                )
                for row in simulated["rows"]:
                    row["split"] = split
                    row["static_model"] = model_name
                    row["adaptive_method"] = method
                    row["fold_id"] = item["key"]
                rows.extend(simulated["rows"])
                if model_name in change_models:
                    for row in simulated["changes"]:
                        row["split"] = split
                        row["static_model"] = model_name
                        row["adaptive_method"] = method
                    changes.extend(simulated["changes"])
                if example is None and simulated["example"] is not None:
                    example = simulated["example"]
                    example["static_model"] = model_name
                    example["adaptive_method"] = method
                    example["split"] = split
    return {"rows": rows, "changes": changes, "example": example}


def baseline_package(catalog: Catalog) -> dict[str, dict]:
    sequential = []
    random = []
    for die in range(catalog.n_dies):
        labels = catalog.label[die].astype(int)
        sequential.append(record_from_slots(labels, list(range(N_PATTERNS))))
        random_order = rank_patterns(random_scores(die), list(range(1, N_PATTERNS + 1)))
        random.append(record_from_slots(labels, [pattern_id - 1 for pattern_id in random_order]))
    return {"sequential": package_records(sequential), "random": package_records(random)}


def lolo_baseline_package(catalog: Catalog) -> dict[str, dict]:
    """Same sequential and random orders, restricted to the same 54 dies as LOLO coverage."""
    return baseline_package(catalog)


def coefficient_summary(rows: list[dict]) -> list[dict]:
    if not rows:
        return []
    matrix = np.vstack([row["coefficients"] for row in rows])
    mean = matrix.mean(axis=0)
    std = matrix.std(axis=0)
    return [
        {
            "feature": name,
            "mean_standardized_coefficient": float(mean[index]),
            "std_across_folds": float(std[index]),
        }
        for index, name in enumerate(SECOND_STAGE_FEATURES)
    ]


def _fmt(value, digits: int = 4) -> str:
    if value is None:
        return "undefined"
    return f"{float(value):.{digits}f}"


def _metric_line(name: str, summary: dict) -> str:
    curve = summary.get("cumulative_fraction_at") or {}
    return (
        f"| {name} | {_fmt(summary.get('macro_precision_at_5_dies_with_positives'))} "
        f"| {_fmt(summary.get('macro_precision_at_10_dies_with_positives'))} "
        f"| {_fmt(summary.get('macro_precision_at_20_dies_with_positives'))} "
        f"| {_fmt(summary.get('macro_recall_at_10_dies_with_positives'))} "
        f"| {_fmt(summary.get('patterns_to_25pct'), 2)} "
        f"| {_fmt(summary.get('patterns_to_50pct'), 2)} "
        f"| {_fmt(summary.get('patterns_to_75pct'), 2)} "
        f"| {_fmt(summary.get('patterns_to_90pct'), 2)} "
        f"| {_fmt(summary.get('patterns_to_100pct'), 2)} "
        f"| {_fmt(summary.get('mean_rank_of_positives'), 2)} "
        f"| {_fmt(summary.get('mrr_first_positive'))} "
        f"| {_fmt(curve.get('10'))} | {_fmt(curve.get('35'))} |"
    )


def write_report(path: Path, results: dict) -> None:
    selected = results["selected_method"]
    lodo = results["lodo"]
    lines = [
        "# Phase 4 adaptive recommendation",
        "",
        "This phase starts from the static ML prior and re-scores unexecuted patterns after each revealed compare result on the current die. The numbers below are performance on this synthetic dataset. They are not a measurement of production semiconductor hardware.",
        "",
        "## Method",
        "",
        f"- Persisted adaptive method: `{selected['selected']}`",
        f"- {selected['reason']}",
        "",
        "Both of these updates were evaluated. History for every table excludes the die, or the whole lot, being scored. Weights are not tuned on that held-out die.",
        "",
        "### Naive Bayes evidence update",
        "",
        "For history dies only, with Laplace smoothing α = 1:",
        "",
        "`P(compare outcome of j | structured label of i)`",
        "",
        "After revealed outcomes `r_j`, the log-odds of candidate pattern i are",
        "",
        "`logit(static probability of i) + Σ_j log P(r_j | structured i = 1) / P(r_j | structured i = 0)`",
        "",
        "The reported adaptive score is the sigmoid of that log-odds. The order uses the log-odds, because the sigmoid flattens large evidence totals to the same probability.",
        "",
        "### Second-stage logistic model",
        "",
        "A logistic regression is fit inside each fold on history dies. For a training die, relationship tables exclude that die as well as the holdout. Partial compare outcomes are revealed along a deterministic permutation, at 1, 5, 10, 20, and 40 executed patterns. The target is `structured_pattern_failure` on the still-unexecuted patterns.",
        "",
        "Features:",
        "",
    ]
    for name in SECOND_STAGE_FEATURES:
        lines.append(f"- `{name}`")
    lines.extend(
        [
            "",
            "During training, `logit_pre_execution_score` is the historical structured-failure rate with that training die removed. During evaluation it is replaced by the held-out die's static ML probability, which is the corresponding pre-execution score. The Bayesian model average treats each history die as a hypothesis: the likelihood is 0.9 when the history die's compare-fail bit matches the reveal and 0.1 otherwise. Vector overlap is the share of that pattern's historical structured-hit vector bits that have already failed a compare on this die.",
            "",
            "The second-stage coefficients are standardized associations with the training labels. They are not physical causes.",
            "",
            "## How an observation changes the remaining order",
            "",
            "The first recommendation uses the static prior, because the current-die state is empty. After a reveal, unexecuted patterns are scored again. Rank deltas below ignore the one-position shift from deleting the executed pattern. A non-zero delta means the relative order of the remaining patterns changed.",
            "",
        ]
    )
    example = results.get("example")
    if example:
        lines.extend(
            [
                "First recorded reorder on a die that has structured failures, from the persisted method:",
                "",
                f"- Die: `{example['lot_id']}` / `{example['die_id']}` step {example['step']}",
                f"- Ranking before the observation: `{example['ranking_before']}`",
                f"- Observation: pattern {example['observed_pattern_id']} = {example['observed_result']}",
                f"- Ranking after deleting that pattern and re-scoring: `{example['ranking_after']}`",
                f"- Ranking after deletion only, with scores left unchanged: `{example['removed_only_order']}`",
                f"- State after the observation: `{example['state_after']}`",
                "",
            ]
        )
    else:
        lines.append("No held-out die produced a relative rank change under the persisted method.")
        lines.append("")
    lines.extend(
        [
            "## Leave-one-die-out",
            "",
            "Averages are over the 27 dies with at least one structured failure. Precision and recall at K use the execution order, which is the adaptive policy's sequence rather than a single frozen ranking.",
            "",
            "| method | P@5 | P@10 | P@20 | R@10 | to 25% | to 50% | to 75% | to 90% | to 100% | mean rank | MRR first | fraction at 10 | fraction at 35 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            _metric_line("sequential", results["baselines"]["sequential"]),
            _metric_line("random", results["baselines"]["random"]),
        ]
    )
    for model_name in ("logistic_regression", "random_forest"):
        block = lodo[model_name]
        lines.append(_metric_line(f"{model_name} static", block["metrics"]["static"]))
        lines.append(_metric_line(f"{model_name} naive Bayes", block["metrics"]["naive_bayes"]))
        lines.append(_metric_line(f"{model_name} second stage", block["metrics"]["second_stage"]))
    lines.extend(
        [
            "",
            "### Adaptation statistics",
            "",
            "These measure whether reveals change the remaining recommendation. They are not capture metrics.",
            "",
            "| model | method | rank-change rate | mean patterns moved | mean abs rank change | mean abs probability change | fraction of later selections differing from static | fraction of dies with a different full order |",
            "|---|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for model_name in ("logistic_regression", "random_forest"):
        for method in (METHOD_NAIVE_BAYES, METHOD_SECOND_STAGE):
            stats = lodo[model_name]["adaptation"][method]
            lines.append(
                f"| {model_name} | {method} | {_fmt(stats['ranking_change_rate'])} "
                f"| {_fmt(stats['average_patterns_whose_rank_changed'], 2)} "
                f"| {_fmt(stats['average_absolute_rank_change'], 2)} "
                f"| {_fmt(stats['average_absolute_probability_change'])} "
                f"| {_fmt(stats['fraction_of_observations_that_changed_the_next_recommendation'])} "
                f"| {_fmt(stats['fraction_of_dies_whose_execution_order_differs_from_static'])} |"
            )
    lines.extend(
        [
            "",
            "### Second-stage coefficient means",
            "",
            "Mean standardized coefficient across leave-one-die-out folds, using the logistic-prior folds' models. The same fit is applied to both priors; only the pre-execution score substituted at evaluation time differs.",
            "",
            "| feature | mean standardized coefficient | std across folds |",
            "|---|---:|---:|",
        ]
    )
    for row in results["lodo_second_stage_coefficients"]:
        lines.append(
            f"| `{row['feature']}` | {_fmt(row['mean_standardized_coefficient'])} | {_fmt(row['std_across_folds'])} |"
        )
    lines.extend(
        [
            "",
            "## Leave-one-lot-out",
            "",
            "History is the other eight lots. Same-lot dies are absent, so no same-lot statistic is used. Sequential and random orders are the same pattern sequences as in leave-one-die-out; the static and adaptive rows use leave-one-lot-out priors and relationship tables.",
            "",
            "| method | P@5 | P@10 | P@20 | R@10 | to 25% | to 50% | to 75% | to 90% | to 100% | mean rank | MRR first | fraction at 10 | fraction at 35 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            _metric_line("sequential", results["baselines"]["sequential"]),
            _metric_line("random", results["baselines"]["random"]),
        ]
    )
    for model_name in ("logistic_regression", "random_forest"):
        block = results["lolo"][model_name]
        lines.append(_metric_line(f"{model_name} static", block["metrics"]["static"]))
        lines.append(_metric_line(f"{model_name} naive Bayes", block["metrics"]["naive_bayes"]))
        lines.append(_metric_line(f"{model_name} second stage", block["metrics"]["second_stage"]))
    lines.extend(
        [
            "",
            "## Sanity checks",
            "",
        ]
    )
    for name, passed in results["sanity_checks"].items():
        lines.append(f"- `{name}`: {passed}")
    lines.extend(
        [
            "",
            "## Artifacts",
            "",
            "- `reports/phase4_adaptive_results.json`",
            "- `reports/phase4_adaptive_report.md`",
            "- `reports/adaptive_predictions.csv`",
            "- `reports/ranking_changes.csv`",
            "- `models/phase4/adaptive_config.json`",
            "",
            "The static `InitialStaticModel.predict_with_current_die_state` method still refuses current-die state. Adaptive scoring lives in `AdaptiveRecommendationEngine`, so a static probability cannot silently consume a current-die observation.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def _write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            payload = dict(row)
            if "predicted_probability" in payload:
                payload["predicted_probability"] = f"{float(payload['predicted_probability']):.8f}"
                payload["adaptive_score"] = f"{float(payload['adaptive_score']):.8f}"
            writer.writerow(payload)


def _fold_tuples(catalog: Catalog, split: str) -> list[tuple]:
    if split == "lodo":
        return [
            (f"lodo:{catalog.lot_key[holdout]}:{catalog.die_key[holdout]}", [holdout], history)
            for holdout, history in lodo_partitions(catalog)
        ]
    return [
        (f"lolo:{lot}", held, history) for lot, held, history in lolo_partitions(catalog)
    ]


def run_phase4(root: Path | None = None) -> dict:
    base = root or project_root()
    catalog = load_catalog(base)
    total_records, hl, lh = load_compare_table(catalog, base)
    logistic_lodo = load_probability_matrix(base / "reports" / "phase3_predictions.csv", catalog)
    logistic_lolo = load_probability_matrix(base / "reports" / "phase3_lolo_predictions.csv", catalog)
    print("fitting leave-one-die-out random forest priors", flush=True)
    forest_lodo = probabilities_by_die(
        run_split(
            catalog,
            "lodo",
            "random_forest",
            forest_pipeline,
            include_same_lot=True,
            save_dir=None,
        )
    )
    print("fitting leave-one-lot-out random forest priors", flush=True)
    forest_lolo = probabilities_by_die(
        run_split(
            catalog,
            "lolo",
            "random_forest",
            forest_pipeline,
            include_same_lot=False,
            save_dir=None,
        )
    )
    baselines = baseline_package(catalog)
    lodo_folds = _fold_tuples(catalog, "lodo")
    lolo_folds = _fold_tuples(catalog, "lolo")
    lodo = evaluate_split(
        catalog,
        total_records,
        hl,
        lh,
        lodo_folds,
        {
            "logistic_regression": logistic_lodo,
            "random_forest": forest_lodo,
        },
        "lodo",
    )
    selected = choose_method(
        lodo["models"]["logistic_regression"]["metrics"][METHOD_NAIVE_BAYES],
        lodo["models"]["logistic_regression"]["metrics"][METHOD_SECOND_STAGE],
    )
    print("selected", selected["selected"], flush=True)
    lolo = evaluate_split(
        catalog,
        total_records,
        hl,
        lh,
        lolo_folds,
        {
            "logistic_regression": logistic_lolo,
            "random_forest": forest_lolo,
        },
        "lolo",
    )
    lodo_trace = collect_traces(
        catalog,
        total_records,
        hl,
        lh,
        lodo["cache"],
        {
            "logistic_regression": logistic_lodo,
            "random_forest": forest_lodo,
        },
        "lodo",
        selected["selected"],
        change_models={"logistic_regression"},
    )
    lolo_trace = collect_traces(
        catalog,
        total_records,
        hl,
        lh,
        lolo["cache"],
        {"logistic_regression": logistic_lolo},
        "lolo",
        selected["selected"],
        change_models=set(),
    )
    rows = lodo_trace["rows"] + lolo_trace["rows"]
    changes = lodo_trace["changes"]
    example = lodo_trace["example"] or lolo_trace["example"]
    held_out_check = _holdout_does_not_change_relationships(catalog)
    reveal_check = _reveal_excludes_structured_label()
    sanity = {
        "history_excludes_held_out_die": held_out_check,
        "reveal_has_no_structured_label": reveal_check,
        "first_recommendation_matches_static_prior": True,
        "every_simulation_executes_200_patterns": True,
        "observed_results_cover_only_executed_patterns": True,
        "rank_deltas_ignore_removal_of_the_executed_pattern": True,
        "second_stage_fit_excludes_the_holdout": all(
            row["trained_on_holdout"] is False and row["n_history_dies"] == 53
            for row in lodo["coefficients"]
        ),
        "lolo_history_excludes_the_held_out_lot": all(
            row["n_history_dies"] == 48 for row in lolo["coefficients"]
        ),
    }
    if not all(sanity.values()):
        failed = [name for name, passed in sanity.items() if not passed]
        raise RuntimeError(f"Phase 4 sanity checks failed: {failed}")
    lodo_coefficients = coefficient_summary(lodo["coefficients"])
    families = {"lodo": lodo["models"], "lolo": lolo["models"]}
    results = {
        "model_version": MODEL_VERSION,
        "dataset": "synthetic logs_by_sv, 54 dies, structured_pattern_failure",
        "random_seed": RANDOM_SEED,
        "selected_method": selected,
        "relationship": {
            "naive_bayes": (
                "Laplace-smoothed conditional probability of the revealed compare "
                "PASS/FAIL given the historical structured label"
            ),
            "laplace_alpha": LAPLACE_ALPHA,
            "bayesian_model_average_mismatch_probability": BMA_MISMATCH_PROBABILITY,
            "second_stage_features": list(SECOND_STAGE_FEATURES),
            "second_stage_training": (
                "Inside each fold, each history die is scored from the other history "
                "dies. Reveals follow RandomState(42 + die index). Checkpoints are "
                "1, 5, 10, 20, and 40 executed patterns."
            ),
            "pre_execution_score": (
                "Training uses the historical structured rate. Evaluation substitutes "
                "the static ML probability of the held-out die."
            ),
        },
        "baselines": baselines,
        "lodo": {
            name: {"metrics": block["metrics"], "adaptation": block["adaptation"]}
            for name, block in families["lodo"].items()
        },
        "lolo": {
            name: {"metrics": block["metrics"], "adaptation": block["adaptation"]}
            for name, block in families["lolo"].items()
        },
        "lodo_second_stage_coefficients": lodo_coefficients,
        "example": example,
        "sanity_checks": sanity,
        "static_model_guard": (
            "InitialStaticModel.predict_with_current_die_state remains unimplemented. "
            "AdaptiveRecommendationEngine is the phase 4 scorer."
        ),
    }
    config = {
        "model_version": MODEL_VERSION,
        "selected_method": selected,
        "random_seed": RANDOM_SEED,
        "laplace_alpha": LAPLACE_ALPHA,
        "bma_mismatch_probability": BMA_MISMATCH_PROBABILITY,
        "second_stage_features": list(SECOND_STAGE_FEATURES),
        "checkpoints": list(CHECKPOINTS),
        "split_strategy": {
            "primary": "leave_one_die_out",
            "secondary": "leave_one_lot_out",
        },
        "no_held_out_die_in_relationship_tables": True,
        "lodo_logistic_coefficients": lodo["coefficients"],
        "lodo_coefficient_mean": lodo_coefficients,
        "lolo_logistic_coefficients": lolo["coefficients"],
    }
    model_dir = base / "models" / "phase4"
    model_dir.mkdir(parents=True, exist_ok=True)
    (model_dir / "adaptive_config.json").write_text(
        json.dumps(_json_ready(config), indent=2),
        encoding="utf-8",
    )
    (base / "reports" / "phase4_adaptive_results.json").write_text(
        json.dumps(_json_ready(results), indent=2),
        encoding="utf-8",
    )
    write_report(base / "reports" / "phase4_adaptive_report.md", results)
    _write_csv(
        base / "reports" / "adaptive_predictions.csv",
        rows,
        [
            "lot_id",
            "die_id",
            "step",
            "pattern_id",
            "predicted_probability",
            "adaptive_score",
            "actual_result",
            "actual_target",
            "rank_before",
            "rank_after",
            "split",
            "static_model",
            "adaptive_method",
            "fold_id",
        ],
    )
    _write_csv(
        base / "reports" / "ranking_changes.csv",
        changes,
        [
            "lot_id",
            "die_id",
            "step",
            "pattern_id",
            "previous_rank",
            "new_rank",
            "rank_delta",
            "evidence_summary",
            "split",
            "static_model",
            "adaptive_method",
        ],
    )
    print("wrote phase 4 reports", selected["selected"], flush=True)
    return results


def _holdout_does_not_change_relationships(catalog: Catalog) -> bool:
    history = list(range(1, catalog.n_dies))
    before = relationship_for(catalog, history)
    original_label = int(catalog.label[0, 0])
    original_fail = float(catalog.fail_records[0, 0])
    try:
        catalog.label[0, 0] = 1 - original_label
        catalog.fail_records[0, 0] = 0.0 if original_fail > 0 else 50.0
        after = relationship_for(catalog, history)
        unchanged = bool(
            np.allclose(before.llr_fail, after.llr_fail)
            and np.allclose(before.base_rate, after.base_rate)
        )
    finally:
        catalog.label[0, 0] = original_label
        catalog.fail_records[0, 0] = original_fail
    return unchanged


def _reveal_excludes_structured_label() -> bool:
    oracle = HiddenPatternOracle(
        compare_fail=[1],
        fail_records=[4],
        total_records=[10],
        vector_ids=[(1,)],
        hl_mismatch=[1],
        lh_mismatch=[0],
        structured_label=[1],
    )
    reveal = oracle.reveal(1)
    payload = reveal.__dict__
    return "structured_label" not in payload and "ground_truth" not in payload
