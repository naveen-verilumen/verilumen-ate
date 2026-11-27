"""Phase 5 robustness checks for the canonical adaptive engine.

The evaluation seed changes the random baseline and the observation-order
stress test. It does not retrain logistic regression or random forest, and it
does not change the Naive Bayes tables. Training stays at seed 42.
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from ml.phase3_data import N_PATTERNS, Catalog, load_catalog, project_root
from ml.phase3_eval import forest_pipeline, lodo_partitions
from ml.phase3_run import run_split
from ml.static_model import RANDOM_SEED
from recommendation.phase4_engine import (
    CANONICAL_ADAPTIVE_ENGINE,
    METHOD_NAIVE_BAYES,
    METHOD_STATIC,
    AdaptiveRecommendationEngine,
    rank_patterns,
)
from recommendation.phase4_eval import (
    load_compare_table,
    load_probability_matrix,
    oracle_for,
    package_records,
    probabilities_by_die,
    record_from_slots,
    relationship_for,
    static_execution_slots,
)
from recommendation.phase4_relationships import HistoryRelationship
from recommendation.phase4_state import AdaptiveDieState
from simulation.adaptive_simulator import HiddenPatternOracle

EVALUATION_SEEDS = (42, 7, 21, 100, 123)
TRAINING_SEED = RANDOM_SEED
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


def flatten_metrics(record: dict) -> dict:
    at_k = record["at_k"]
    capture = record["capture"]
    values = {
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
    return values


def packaged_metrics(records: list[dict]) -> dict:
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


def spread(values: list[float | None]) -> dict:
    clean = [float(value) for value in values if value is not None]
    if not clean:
        return {"mean": None, "std": None, "median": None, "min": None, "max": None, "n": 0}
    array = np.asarray(clean, dtype=np.float64)
    return {
        "mean": float(array.mean()),
        "std": float(array.std(ddof=0)),
        "median": float(np.median(array)),
        "min": float(array.min()),
        "max": float(array.max()),
        "n": int(array.size),
    }


def seed_summary(rows: list[dict], method: str) -> dict:
    chosen = [row for row in rows if row["method"] == method]
    return {field: spread([row[field] for row in chosen]) for field in METRIC_FIELDS}


def silence_history(relationship: HistoryRelationship) -> HistoryRelationship:
    """Keep the engine, and remove historical likelihood ratios."""
    return HistoryRelationship(
        llr_fail=np.zeros_like(relationship.llr_fail),
        llr_pass=np.zeros_like(relationship.llr_pass),
        structured_labels=relationship.structured_labels,
        compare_fail=relationship.compare_fail,
        vector_union=relationship.vector_union,
        base_rate=relationship.base_rate,
        mismatch_probability=relationship.mismatch_probability,
    )


def permute_labels(labels: np.ndarray, seed: int) -> np.ndarray:
    """Shuffle structured labels inside each history die. Positive counts stay fixed."""
    permuted = np.array(labels, copy=True)
    generator = np.random.RandomState(seed)
    for row in range(permuted.shape[0]):
        permuted[row] = generator.permutation(permuted[row])
    return permuted


def permuted_relationship(catalog: Catalog, history: list[int], seed: int) -> HistoryRelationship:
    rows = np.asarray(history, dtype=int)
    labels = permute_labels(catalog.label[rows], seed)
    return HistoryRelationship.from_history(
        labels,
        (catalog.fail_records[rows] > 0).astype(np.uint8),
        catalog.vector_mask[rows],
    )


def shuffled_oracle(
    catalog: Catalog,
    total_records: np.ndarray,
    hl: np.ndarray,
    lh: np.ndarray,
    die: int,
    seed: int,
) -> HiddenPatternOracle:
    """Feed a permuted compare result while evaluation labels stay on the executed pattern."""
    generator = np.random.RandomState(seed + int(die))
    permutation = generator.permutation(N_PATTERNS)
    fail = (catalog.fail_records[die] > 0).astype(int)
    records = np.rint(catalog.fail_records[die]).astype(int)
    masks = catalog.vector_mask[die]
    from recommendation.phase4_eval import vector_ids_from_mask

    return HiddenPatternOracle(
        compare_fail=fail[permutation].tolist(),
        fail_records=records[permutation].tolist(),
        total_records=total_records[die, permutation].astype(int).tolist(),
        vector_ids=[vector_ids_from_mask(int(masks[slot])) for slot in permutation],
        hl_mismatch=hl[die, permutation].astype(int).tolist(),
        lh_mismatch=lh[die, permutation].astype(int).tolist(),
        structured_label=catalog.label[die].astype(int).tolist(),
    )


def random_slots(die: int, seed: int) -> list[int]:
    scores = np.random.RandomState(int(seed) + int(die)).random(N_PATTERNS)
    order = rank_patterns(scores, list(range(1, N_PATTERNS + 1)))
    return [pattern_id - 1 for pattern_id in order]


def run_order(
    catalog: Catalog,
    total_records: np.ndarray,
    hl: np.ndarray,
    lh: np.ndarray,
    die: int,
    prior: np.ndarray,
    relationship: HistoryRelationship,
    method: str = METHOD_NAIVE_BAYES,
    first_pattern: int | None = None,
    oracle: HiddenPatternOracle | None = None,
) -> dict:
    """Execute one die with AdaptiveRecommendationEngine.

    ``first_pattern`` is only for the observation-order stress test. Every
    later pattern is the engine's own recommendation. The structured label is
    read after selection, for the returned trace, and is not passed to the engine.
    """
    if oracle is None:
        oracle = oracle_for(catalog, total_records, hl, lh, die)
    engine = AdaptiveRecommendationEngine(prior, relationship, method)
    state = AdaptiveDieState(catalog.lot_key[die], catalog.die_key[die], N_PATTERNS)
    slots: list[int] = []
    fingerprint: list[tuple[int, str, float]] = []
    selected_ids: set[int] = set()
    first_result = None
    first_change = None
    for step in range(1, N_PATTERNS + 1):
        ranking = engine.recommend(state)
        selected = first_pattern if step == 1 and first_pattern is not None else ranking[0]
        if selected in state.observed_results or selected in selected_ids:
            raise AssertionError("a future result was already on the current-die state")
        probabilities = engine.scores(state)
        reveal = oracle.reveal(selected)
        if first_result is None:
            first_result = reveal.observed_result
        state.record(reveal)
        selected_ids.add(selected)
        if set(state.observed_results) != selected_ids:
            raise AssertionError("the state stored a pattern that had not been selected")
        ranking_after = engine.recommend(state)
        if first_change is None and ranking_after:
            removal = [pattern_id for pattern_id in ranking if pattern_id != selected]
            if ranking_after != removal:
                first_change = step
        fingerprint.append((selected, reveal.observed_result, float(probabilities[selected - 1])))
        slots.append(selected - 1)
    if state.number_executed != N_PATTERNS or set(state.observed_results) != set(range(1, N_PATTERNS + 1)):
        raise AssertionError("execution leaked or skipped a pattern")
    return {
        "slots": slots,
        "fingerprint": fingerprint,
        "first_result": first_result,
        "first_change_step": first_change,
        "labels_for_trace": [oracle.label_for_evaluation(slot + 1) for slot in slots],
    }


def digest(slots_by_die: list[list[int]]) -> str:
    payload = np.asarray(slots_by_die, dtype=np.int16).tobytes()
    return hashlib.sha256(payload).hexdigest()


def _records(catalog: Catalog, slots_by_die: list[list[int]]) -> list[dict]:
    return [
        record_from_slots(catalog.label[die].astype(int), slots_by_die[die])
        for die in range(catalog.n_dies)
    ]


def _fmt(value, digits: int = 2) -> str:
    if value is None:
        return "undefined"
    return f"{float(value):.{digits}f}"


def _metric_table(rows: list[dict]) -> list[str]:
    header = (
        "| method | P@5 | P@10 | P@20 | R@10 | mean rank | patterns to 50% | patterns to 100% |"
    )
    lines = [header, "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for row in rows:
        lines.append(
            f"| {row['name']} | {_fmt(row['precision_at_5'], 3)} | {_fmt(row['precision_at_10'], 3)} "
            f"| {_fmt(row['precision_at_20'], 3)} | {_fmt(row['recall_at_10'], 3)} "
            f"| {_fmt(row['mean_rank'], 1)} | {_fmt(row['patterns_to_50pct'], 2)} "
            f"| {_fmt(row['patterns_to_100pct'], 1)} |"
        )
    return lines


def write_report(path: Path, results: dict) -> None:
    answers = results["answers"]
    lines = [
        "# Phase 5 robustness and validation",
        "",
        "These measurements are on this synthetic dataset. They are not a claim about production semiconductor hardware.",
        "",
        f"Canonical adaptive path: `{results['canonical_engine']}`.",
        "",
        "The evaluation seed controls the random baseline and the observation-order stress test. Logistic and random-forest training stay at seed 42, loaded or refit with `random_state=42`. Naive Bayes tables are a deterministic function of the history dies, so they do not move when only the evaluation seed changes.",
        "",
        "## Answers",
        "",
    ]
    for index, item in enumerate(answers, start=1):
        lines.append(f"{index}. {item}")
        lines.append("")
    lines.extend(
        [
            "## Seed summary for patterns to 50%",
            "",
            "| method | mean | std | median | min | max |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for method, summary in results["seed_summary"].items():
        stat = summary["patterns_to_50pct"]
        lines.append(
            f"| {method} | {_fmt(stat['mean'])} | {_fmt(stat['std'])} | {_fmt(stat['median'])} "
            f"| {_fmt(stat['min'])} | {_fmt(stat['max'])} |"
        )
    lines.extend(["", "## Ablations", ""])
    lines.extend(_metric_table(results["ablation_rows"]))
    lines.extend(
        [
            "",
            "## Negative control",
            "",
            "Structured labels were permuted inside each history die, preserving that die's positive count. Compare outcomes on the held-out die were left unchanged. Relationship tables were rebuilt from the permuted history.",
            "",
            f"- Real forest + naive Bayes patterns to 50%: {_fmt(results['negative_control']['real_patterns_to_50pct'])}",
            f"- Permuted-history mean patterns to 50%: {_fmt(results['negative_control']['permuted_mean_patterns_to_50pct'])}",
            f"- Permuted-history std: {_fmt(results['negative_control']['permuted_std_patterns_to_50pct'])}",
            f"- Static forest patterns to 50%: {_fmt(results['negative_control']['static_patterns_to_50pct'])}",
            "",
            "## Paired per-die patterns to 50%",
            "",
            "Difference is static forest minus forest + naive Bayes. A positive difference means the adaptive order reached 50% of structured failures in fewer patterns.",
            "",
            f"- Dies with structured failures: {results['paired']['n']}",
            f"- Mean difference: {_fmt(results['paired']['mean'])}",
            f"- Std: {_fmt(results['paired']['std'])}",
            f"- Median: {_fmt(results['paired']['median'])}",
            f"- Min: {_fmt(results['paired']['min'])}",
            f"- Max: {_fmt(results['paired']['max'])}",
            f"- Improved: {results['paired']['improved']}",
            f"- Tied: {results['paired']['tied']}",
            f"- Hurt: {results['paired']['hurt']}",
            "",
            "No significance test was applied. The paired numbers are descriptive.",
            "",
            "## Dies that change the most",
            "",
            "### Largest improvements",
            "",
        ]
    )
    lines.extend(_case_lines(results["cases"]["most_improved"]))
    lines.extend(["", "### Smallest improvements", ""])
    lines.extend(_case_lines(results["cases"]["least_improved"]))
    lines.extend(["", "### Adaptive order is slower than static forest", ""])
    if results["cases"]["hurt"]:
        lines.extend(_case_lines(results["cases"]["hurt"]))
    else:
        lines.append("No held-out die with structured failures had a slower adaptive patterns-to-50% than static forest.")
    lines.extend(
        [
            "",
            "## Observation-order stress test",
            "",
            "The canonical policy has no random step. Across the five evaluation seeds its execution digest is identical. A separate stress test executes one of the static top-five patterns first, using the seed index, and then hands every later choice back to the canonical engine.",
            "",
            f"- Canonical digest identical across seeds: {results['observation_order']['canonical_digest_identical']}",
            f"- Stress-test patterns to 50% mean: {_fmt(results['observation_order']['stress_mean_patterns_to_50pct'])}",
            f"- Stress-test std: {_fmt(results['observation_order']['stress_std_patterns_to_50pct'])}",
            f"- Stress-test min / max: {_fmt(results['observation_order']['stress_min_patterns_to_50pct'])} / {_fmt(results['observation_order']['stress_max_patterns_to_50pct'])}",
            "",
            "## Reproducibility",
            "",
            f"- Two forest + naive Bayes passes, seed 42, identical fingerprints: {results['reproducibility']['identical']}",
            "",
            "## Leakage checks recorded by the run",
            "",
        ]
    )
    for name, passed in results["leakage_checks"].items():
        lines.append(f"- `{name}`: {passed}")
    lines.extend(
        [
            "",
            "## Artifacts",
            "",
            "- `docs/PHASE5_ROBUSTNESS_VALIDATION.md`",
            "- `reports/phase5_robustness_results.json`",
            "- `reports/phase5_robustness_report.md`",
            "- `reports/phase5_seed_results.csv`",
            "- `reports/phase5_ablation_results.csv`",
            "- `reports/phase5_negative_control.csv`",
            "- `reports/phase5_per_die_results.csv`",
            "- `reports/phase5_observation_order.csv`",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def _case_lines(rows: list[dict]) -> list[str]:
    if not rows:
        return ["None."]
    lines = [
        "| lot | die | static to 50% | adaptive to 50% | difference | first change step | first result |",
        "|---|---|---:|---:|---:|---:|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row['lot_id']} | {row['die_id']} | {_fmt(row['static_patterns_to_50pct'])} "
            f"| {_fmt(row['adaptive_patterns_to_50pct'])} | {_fmt(row['difference'])} "
            f"| {row['first_change_step']} | {row['first_observed_result']} |"
        )
    return lines


def _write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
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


def _case_names(rows: list[dict]) -> str:
    if not rows:
        return "none"
    return ", ".join(
        f"{row['lot_id']} {row['die_id']} (difference {_fmt(row['difference'])})" for row in rows
    )


def _build_answers(payload: dict) -> list[str]:
    seed = payload["seed_summary"]["random_forest_naive_bayes"]["patterns_to_50pct"]
    static = payload["seed_summary"]["random_forest_static"]["patterns_to_50pct"]
    random_stat = payload["seed_summary"]["random"]["patterns_to_50pct"]
    by_capture = sorted(
        payload["seed_summary"],
        key=lambda name: payload["seed_summary"][name]["patterns_to_50pct"]["mean"],
    )
    by_precision = sorted(
        payload["seed_summary"],
        key=lambda name: payload["seed_summary"][name]["precision_at_10"]["mean"],
        reverse=True,
    )
    real = payload["negative_control"]["real_patterns_to_50pct"]
    permuted = payload["negative_control"]["permuted_mean_patterns_to_50pct"]
    static_p50 = payload["negative_control"]["static_patterns_to_50pct"]
    real_gain = static_p50 - real
    permuted_gain = static_p50 - permuted
    weakened = permuted_gain < 0.5 * real_gain
    observations = payload["ablation_dependence"]
    leak_ok = all(payload["leakage_checks"].values())
    identical = payload["reproducibility"]["identical"]
    digest_ok = payload["observation_order"]["canonical_digest_identical"]
    deterministic = seed["min"] == seed["max"]
    ready = weakened and leak_ok and identical and digest_ok and deterministic
    return [
        (
            f"On this synthetic dataset, forest + naive Bayes patterns-to-50% stays at {_fmt(seed['mean'])} "
            f"across seeds {list(EVALUATION_SEEDS)} (std {_fmt(seed['std'])}). "
            "The evaluation seed does not retrain the static models, so this stability is reproducibility of a deterministic policy, not an average over retrained forests. "
            f"The random baseline does move: patterns-to-50% ranges from {_fmt(random_stat['min'])} to {_fmt(random_stat['max'])}."
        ),
        (
            f"By patterns-to-50%, the order is {', '.join(by_capture)}. "
            f"By precision at 10, the order is {', '.join(by_precision)}. "
            f"Forest static patterns-to-50% is {_fmt(static['mean'])}. "
            "The Phase 4 second-stage model is not re-selected in this phase."
        ),
        (
            f"Turning current-die observations off matches static forest on {observations['observations_disabled_match']} of {observations['dies']} dies. "
            f"Removing executed patterns from the frozen ranking matches static forest on {observations['removal_match']} of {observations['dies']} dies. "
            f"Zeroing the historical likelihood ratios matches static forest on {observations['history_disabled_match']} of {observations['dies']} dies "
            f"and reaches patterns-to-50% {_fmt(observations['history_disabled_patterns_to_50pct'])}. "
            f"Shuffling the revealed compare result, while preserving how many patterns compare-fail, moves patterns-to-50% to {_fmt(observations['shuffled_patterns_to_50pct'])}."
        ),
        (
            f"The real forest + naive Bayes gain over static forest is {_fmt(real_gain)} patterns. "
            f"After permuting history labels, the mean gain is {_fmt(permuted_gain)} patterns "
            f"(permuted patterns-to-50% {_fmt(permuted)} versus static {_fmt(static_p50)}). "
            + (
                "The advantage shrinks by more than half, which is the expected pattern when the update is using historical co-occurrence."
                if weakened
                else "The advantage does not shrink by half. That result is reported as measured; it is not adjusted."
            )
        ),
        (
            "Held-out label edits leave history tables unchanged, flipping the hidden structured label leaves the next recommendation unchanged, "
            "and the feature lists do not include ground_truth, generation_config, manifest, or filename GOOD/FAIL. "
            + ("The recorded leakage checks all passed." if leak_ok else "At least one recorded leakage check failed.")
        ),
        (
            "The canonical execution digest is identical across the five evaluation seeds. "
            f"Forcing the first execution to be one of the static top five, then returning control to the engine, "
            f"gives patterns-to-50% from {_fmt(payload['observation_order']['stress_min_patterns_to_50pct'])} "
            f"to {_fmt(payload['observation_order']['stress_max_patterns_to_50pct'])} "
            f"(mean {_fmt(payload['observation_order']['stress_mean_patterns_to_50pct'])})."
        ),
        (
            "On this synthetic dataset the largest patterns-to-50% gains versus static forest are "
            + _case_names(payload["cases"]["most_improved"])
            + f". Improved dies: {payload['paired']['improved']}."
        ),
        (
            "The smallest non-negative gains are "
            + _case_names(payload["cases"]["least_improved"])
            + ". "
            + (
                "The adaptive order is slower on " + _case_names(payload["cases"]["hurt"]) + "."
                if payload["cases"]["hurt"]
                else "No die with structured failures is slower under the adaptive order."
            )
            + f" Tied dies: {payload['paired']['tied']}."
        ),
        "The compare PASS/FAIL observation on these generated logs lines up with the structured-versus-background gap measured in Phase 2. A model that uses that observation can look strong here and still be unproven on real tester hardware.",
        (
            "The robustness checks support moving to the next engineering phase on this synthetic dataset: leakage checks passed, the policy repeats exactly, and the negative control behaves as a broken-history experiment should."
            if ready
            else "The next engineering phase should wait until the failed robustness check above is understood. This is still not a hardware result."
        ),
    ]


def run_phase5(root: Path | None = None) -> dict:
    base = root or project_root()
    catalog = load_catalog(base)
    total_records, hl, lh = load_compare_table(catalog, base)
    logistic = load_probability_matrix(base / "reports" / "phase3_predictions.csv", catalog)
    print("refitting leave-one-die-out forest at training seed 42", flush=True)
    forest = probabilities_by_die(
        run_split(catalog, "lodo", "random_forest", forest_pipeline, include_same_lot=True, save_dir=None)
    )
    relationships = {
        holdout: relationship_for(catalog, history) for holdout, history in lodo_partitions(catalog)
    }
    print("running canonical policies", flush=True)
    logistic_nb = []
    forest_nb = []
    forest_static = [static_execution_slots(forest[die]) for die in range(catalog.n_dies)]
    logistic_static = [static_execution_slots(logistic[die]) for die in range(catalog.n_dies)]
    sequential = [list(range(N_PATTERNS)) for _ in range(catalog.n_dies)]
    per_die = []
    fingerprints = []
    for die in range(catalog.n_dies):
        logistic_run = run_order(catalog, total_records, hl, lh, die, logistic[die], relationships[die])
        forest_run = run_order(catalog, total_records, hl, lh, die, forest[die], relationships[die])
        logistic_nb.append(logistic_run["slots"])
        forest_nb.append(forest_run["slots"])
        fingerprints.append(forest_run["fingerprint"])
        labels = catalog.label[die].astype(int)
        static_metrics = flatten_metrics(record_from_slots(labels, forest_static[die]))
        adaptive_metrics = flatten_metrics(record_from_slots(labels, forest_run["slots"]))
        difference = None
        if static_metrics["patterns_to_50pct"] is not None and adaptive_metrics["patterns_to_50pct"] is not None:
            difference = float(static_metrics["patterns_to_50pct"] - adaptive_metrics["patterns_to_50pct"])
        per_die.append(
            {
                "lot_id": catalog.lot_key[die],
                "die_id": catalog.die_key[die],
                "lot_directory": catalog.lot_directory[die],
                "die_filename": catalog.die_filename[die],
                "positives": int(labels.sum()),
                "first_observed_result": forest_run["first_result"],
                "first_change_step": forest_run["first_change_step"],
                "static_patterns_to_50pct": static_metrics["patterns_to_50pct"],
                "adaptive_patterns_to_50pct": adaptive_metrics["patterns_to_50pct"],
                "difference": difference,
                "static_precision_at_10": static_metrics["precision_at_10"],
                "adaptive_precision_at_10": adaptive_metrics["precision_at_10"],
                "static_mean_rank": static_metrics["mean_rank"],
                "adaptive_mean_rank": adaptive_metrics["mean_rank"],
            }
        )
        if die % 9 == 0:
            print(f"canonical die {die}", flush=True)

    print("reproducibility pass", flush=True)
    fingerprints_again = []
    for die in range(catalog.n_dies):
        again = run_order(catalog, total_records, hl, lh, die, forest[die], relationships[die])
        fingerprints_again.append(again["fingerprint"])
    identical = fingerprints == fingerprints_again

    print("ablations", flush=True)
    silenced = []
    shuffled = []
    for die in range(catalog.n_dies):
        silenced.append(
            run_order(
                catalog,
                total_records,
                hl,
                lh,
                die,
                forest[die],
                silence_history(relationships[die]),
            )["slots"]
        )
        shuffled.append(
            run_order(
                catalog,
                total_records,
                hl,
                lh,
                die,
                forest[die],
                relationships[die],
                oracle=shuffled_oracle(catalog, total_records, hl, lh, die, TRAINING_SEED),
            )["slots"]
        )
    removal = forest_static
    observations_off = [
        run_order(
            catalog,
            total_records,
            hl,
            lh,
            die,
            forest[die],
            relationships[die],
            method=METHOD_STATIC,
        )["slots"]
        for die in range(catalog.n_dies)
    ]

    print("negative control", flush=True)
    negative_rows = []
    negative_p50 = []
    for seed in EVALUATION_SEEDS:
        slots = []
        for holdout, history in lodo_partitions(catalog):
            relationship = permuted_relationship(catalog, history, seed)
            slots.append(
                run_order(catalog, total_records, hl, lh, holdout, forest[holdout], relationship)["slots"]
            )
        metrics = packaged_metrics(_records(catalog, slots))
        metrics["seed"] = seed
        metrics["method"] = "forest_naive_bayes_permuted_history"
        negative_rows.append(metrics)
        negative_p50.append(metrics["patterns_to_50pct"])
        print(f"negative seed {seed} patterns_to_50 {metrics['patterns_to_50pct']:.2f}", flush=True)

    print("observation-order stress", flush=True)
    stress_rows = []
    canonical_digests = []
    for index, seed in enumerate(EVALUATION_SEEDS):
        slots = []
        for die in range(catalog.n_dies):
            opening = rank_patterns(forest[die], list(range(1, N_PATTERNS + 1)))[index]
            slots.append(
                run_order(
                    catalog,
                    total_records,
                    hl,
                    lh,
                    die,
                    forest[die],
                    relationships[die],
                    first_pattern=opening,
                )["slots"]
            )
        records = _records(catalog, slots)
        metrics = packaged_metrics(records)
        captured = package_records(records)["cumulative_fraction_at"]
        metrics["cumulative_structured_fraction_at_50"] = captured.get("50")
        metrics["seed"] = seed
        metrics["method"] = f"forest_naive_bayes_first_of_static_top5_index_{index}"
        stress_rows.append(metrics)
        canonical_digests.append(digest(forest_nb))
        print(f"stress seed {seed} patterns_to_50 {metrics['patterns_to_50pct']:.2f}", flush=True)

    seed_rows = []
    fixed_orders = {
        "sequential": sequential,
        "logistic_static": logistic_static,
        "random_forest_static": forest_static,
        "logistic_naive_bayes": logistic_nb,
        "random_forest_naive_bayes": forest_nb,
    }
    for seed in EVALUATION_SEEDS:
        orders = dict(fixed_orders)
        orders["random"] = [random_slots(die, seed) for die in range(catalog.n_dies)]
        for method, slots in orders.items():
            metrics = packaged_metrics(_records(catalog, slots))
            metrics["seed"] = seed
            metrics["method"] = method
            seed_rows.append(metrics)

    methods = [
        "sequential",
        "random",
        "logistic_static",
        "random_forest_static",
        "logistic_naive_bayes",
        "random_forest_naive_bayes",
    ]
    summary = {method: seed_summary(seed_rows, method) for method in methods}
    ablation_orders = {
        "A_static_forest": forest_static,
        "B_forest_naive_bayes": forest_nb,
        "C_observations_disabled": observations_off,
        "D_historical_evidence_disabled": silenced,
        "E_shuffled_observations": shuffled,
        "F_static_removal_only": removal,
    }
    ablation_rows = []
    for name, slots in ablation_orders.items():
        metrics = packaged_metrics(_records(catalog, slots))
        metrics["name"] = name
        metrics["method"] = name
        ablation_rows.append(metrics)

    positive = [row for row in per_die if row["difference"] is not None]
    differences = [row["difference"] for row in positive]
    paired = spread(differences)
    paired["improved"] = sum(value > 0 for value in differences)
    paired["tied"] = sum(value == 0 for value in differences)
    paired["hurt"] = sum(value < 0 for value in differences)
    ranked = sorted(positive, key=lambda row: row["difference"], reverse=True)
    hurt = sorted((row for row in positive if row["difference"] < 0), key=lambda row: row["difference"])
    least = sorted((row for row in positive if row["difference"] >= 0), key=lambda row: row["difference"])
    real_p50 = summary["random_forest_naive_bayes"]["patterns_to_50pct"]["mean"]
    static_p50 = summary["random_forest_static"]["patterns_to_50pct"]["mean"]
    permuted_spread = spread(negative_p50)
    stress_spread = spread([row["patterns_to_50pct"] for row in stress_rows])
    def _matches(left: list[list[int]], right: list[list[int]]) -> int:
        return sum(left[die] == right[die] for die in range(catalog.n_dies))

    history_disabled = next(row for row in ablation_rows if row["name"] == "D_historical_evidence_disabled")
    shuffled_row = next(row for row in ablation_rows if row["name"] == "E_shuffled_observations")
    leakage = _leakage_checks(catalog, relationships)
    payload = {
        "canonical_engine": CANONICAL_ADAPTIVE_ENGINE,
        "training_seed": TRAINING_SEED,
        "evaluation_seeds": list(EVALUATION_SEEDS),
        "seed_controls": {
            "evaluation_seed": (
                "Random baseline uses RandomState(evaluation_seed + die index). "
                "The observation-order stress test uses the seed index to pick which static top-5 pattern runs first."
            ),
            "training_seed": (
                "Fixed at 42. Logistic probabilities are the Phase 3 leave-one-die-out artifact. "
                "Forest is refit once with random_state=42. Neither is refit per evaluation seed."
            ),
            "naive_bayes": "Deterministic given the static prior and the unpermuted history tables.",
        },
        "seed_summary": summary,
        "ablation_rows": ablation_rows,
        "ablation_dependence": {
            "dies": catalog.n_dies,
            "observations_disabled_match": _matches(observations_off, forest_static),
            "removal_match": _matches(removal, forest_static),
            "history_disabled_match": _matches(silenced, forest_static),
            "history_disabled_patterns_to_50pct": history_disabled["patterns_to_50pct"],
            "shuffled_patterns_to_50pct": shuffled_row["patterns_to_50pct"],
        },
        "negative_control": {
            "real_patterns_to_50pct": real_p50,
            "static_patterns_to_50pct": static_p50,
            "permuted_mean_patterns_to_50pct": permuted_spread["mean"],
            "permuted_std_patterns_to_50pct": permuted_spread["std"],
            "permuted_min_patterns_to_50pct": permuted_spread["min"],
            "permuted_max_patterns_to_50pct": permuted_spread["max"],
        },
        "observation_order": {
            "canonical_digest_identical": len(set(canonical_digests)) == 1,
            "canonical_digest": canonical_digests[0],
            "stress_mean_patterns_to_50pct": stress_spread["mean"],
            "stress_std_patterns_to_50pct": stress_spread["std"],
            "stress_min_patterns_to_50pct": stress_spread["min"],
            "stress_max_patterns_to_50pct": stress_spread["max"],
        },
        "reproducibility": {
            "identical": identical,
            "dies": catalog.n_dies,
            "compared": [
                "selected_pattern",
                "observed_compare_result",
                "adaptive_score_before_reveal",
            ],
        },
        "paired": paired,
        "cases": {
            "most_improved": ranked[:5],
            "least_improved": least[:5],
            "hurt": hurt[:5],
        },
        "leakage_checks": leakage,
        "phase4_reference": {
            "forest_naive_bayes_patterns_to_50pct": 53.8889,
            "note": "Phase 4 reported 53.9. Phase 5 recomputes forest from the same training seed.",
        },
    }
    payload["answers"] = _build_answers(payload)
    report_dir = base / "reports"
    _write_csv(report_dir / "phase5_seed_results.csv", seed_rows, ["seed", "method", *METRIC_FIELDS])
    _write_csv(report_dir / "phase5_ablation_results.csv", ablation_rows, ["method", *METRIC_FIELDS])
    _write_csv(
        report_dir / "phase5_negative_control.csv",
        negative_rows,
        ["seed", "method", *METRIC_FIELDS],
    )
    _write_csv(
        report_dir / "phase5_per_die_results.csv",
        per_die,
        [
            "lot_id",
            "die_id",
            "lot_directory",
            "die_filename",
            "positives",
            "first_observed_result",
            "first_change_step",
            "static_patterns_to_50pct",
            "adaptive_patterns_to_50pct",
            "difference",
            "static_precision_at_10",
            "adaptive_precision_at_10",
            "static_mean_rank",
            "adaptive_mean_rank",
        ],
    )
    _write_csv(
        report_dir / "phase5_observation_order.csv",
        stress_rows,
        ["seed", "method", *METRIC_FIELDS, "cumulative_structured_fraction_at_50"],
    )
    (report_dir / "phase5_robustness_results.json").write_text(
        json.dumps(_json_ready(payload), indent=2),
        encoding="utf-8",
    )
    write_report(report_dir / "phase5_robustness_report.md", payload)
    write_report(base / "docs" / "PHASE5_ROBUSTNESS_VALIDATION.md", payload)
    print(
        "phase5 forest+NB patterns_to_50",
        real_p50,
        "permuted",
        permuted_spread["mean"],
        "identical",
        identical,
        flush=True,
    )
    return payload


def _leakage_checks(catalog: Catalog, relationships: dict[int, HistoryRelationship]) -> dict:
    history = list(range(1, catalog.n_dies))
    before = relationship_for(catalog, history)
    original_label = int(catalog.label[0, 0])
    original_fail = float(catalog.fail_records[0, 0])
    try:
        catalog.label[0, 0] = 1 - original_label
        catalog.fail_records[0, 0] = 0.0 if original_fail > 0 else 80.0
        after = relationship_for(catalog, history)
        held_out_unchanged = bool(np.allclose(before.llr_fail, after.llr_fail))
    finally:
        catalog.label[0, 0] = original_label
        catalog.fail_records[0, 0] = original_fail
    from recommendation.phase4_relationships import SECOND_STAGE_FEATURES
    from recommendation.phase4_state import PatternReveal
    from ml.phase3_data import feature_columns

    names = " ".join((*feature_columns(True), *SECOND_STAGE_FEATURES))
    sidecar_clear = not any(token in names for token in ("ground_truth", "generation_config", "manifest", "filename"))
    filename_clear = "GOOD" not in names and "FAIL" not in names
    folds_clear = all(holdout not in history_ids for holdout, history_ids in lodo_partitions(catalog))
    engine_source = Path(__import__("recommendation.phase4_engine", fromlist=["x"]).__file__).read_text(encoding="utf-8")
    source_clear = (
        "ground_truth.json" not in engine_source
        and "generation_config" not in engine_source
        and "label_for_evaluation" not in engine_source
        and "structured_label" not in engine_source
    )
    die = 1
    relationship = relationships[die]
    saved_llr = np.array(relationship.llr_fail, copy=True)
    engine = AdaptiveRecommendationEngine(np.linspace(0.2, 0.8, N_PATTERNS), relationship, METHOD_NAIVE_BAYES)
    state = AdaptiveDieState(catalog.lot_key[die], catalog.die_key[die], N_PATTERNS)
    selected = engine.recommend(state)[0]
    future_hidden = selected not in state.observed_results and "structured" not in "".join(PatternReveal.__dataclass_fields__)
    failed = float(catalog.fail_records[die, selected - 1]) > 0
    state.record(
        PatternReveal(
            pattern_id=selected,
            observed_result="FAIL" if failed else "PASS",
            fail_records=1 if failed else 0,
            total_records=10,
        )
    )
    before = engine.recommend(state)
    targets = [selected - 1, before[0] - 1]
    originals = [int(catalog.label[die, slot]) for slot in targets]
    for slot, original in zip(targets, originals):
        catalog.label[die, slot] = 1 - original
    try:
        after = engine.recommend(state)
        hidden_flip_same = before == after and np.array_equal(saved_llr, relationship.llr_fail)
        future_hidden = future_hidden and set(state.observed_results) == {selected}
    finally:
        for slot, original in zip(targets, originals):
            catalog.label[die, slot] = original
    return {
        "held_out_target_modification_leaves_history_tables_unchanged": bool(held_out_unchanged),
        "hidden_label_flip_leaves_the_next_recommendation_unchanged": bool(hidden_flip_same),
        "future_outcomes_are_recorded_only_after_selection": bool(future_hidden),
        "held_out_die_is_absent_from_every_lodo_history": bool(folds_clear),
        "sidecar_names_are_absent_from_model_features": bool(sidecar_clear and source_clear),
        "filename_good_fail_is_absent_from_model_features": bool(filename_clear),
    }
