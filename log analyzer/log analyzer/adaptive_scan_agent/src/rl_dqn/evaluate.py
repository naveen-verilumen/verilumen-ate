"""Leave-one-die-out DQN evaluation.

Training-die forest scores come from the existing two-way cross-fit. The
holdout forest is fit on the training partition only. The saved contextual
bandit orders are read from the existing report and are not retrained.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np

from ml.phase3_data import Catalog, features_for_patterns
from rl.environment import ScanEpisode
from rl.evaluate import (
    assert_fold_isolated,
    baseline_orders,
    cross_fit_scores,
    historical_columns,
    holdout_forest,
    lodo_partitions,
    make_episode,
    paired_summary,
    score_order,
)
from rl.reward import PRIMARY_HIT_WEIGHT, PRIMARY_STEP_COST, RewardConfig
from rl_dqn.agent import DQNAgent, DQNConfig
from rl_dqn.checkpoints import (
    ensure_identity,
    experiment_identity,
    load_completed_folds,
    save_completed_fold,
    write_status,
)
from rl_dqn.train import rollout, train_episode

LOWER_IS_BETTER = {"patterns_to_50pct", "patterns_to_first", "mean_rank_of_positives"}


def paired_bootstrap(diffs: list[float], seed: int, draws: int = 1000) -> list[float] | None:
    """Percentile interval of the paired mean. Dies are treated as exchangeable."""
    values = np.asarray(diffs, dtype=np.float64)
    if values.size < 2:
        return None
    rng = np.random.default_rng(seed)
    means = np.empty(draws, dtype=np.float64)
    for index in range(draws):
        means[index] = float(rng.choice(values, size=values.size, replace=True).mean())
    low, high = np.quantile(means, [0.025, 0.975])
    return [float(low), float(high)]


def _episode_builder(
    catalog: Catalog,
    die: int,
    rf_scores: np.ndarray,
    features: np.ndarray,
    reward: RewardConfig,
) -> Callable[[], ScanEpisode]:
    scores = np.array(rf_scores, dtype=np.float64, copy=True)
    matrix = np.array(features, dtype=np.float64, copy=True)

    def build() -> ScanEpisode:
        return make_episode(catalog, die, scores, matrix, reward)

    return build


def train_fold(
    catalog: Catalog,
    history: list[int],
    scores: dict[int, np.ndarray],
    reward: RewardConfig,
    config: DQNConfig,
) -> DQNAgent:
    """Train on ``history`` only, then freeze. The holdout index must already be absent."""
    builders: dict[int, Callable[[], ScanEpisode]] = {}
    norm_rows = []
    for die in history:
        others = [index for index in history if index != die]
        assert_fold_isolated(die, others)
        features = features_for_patterns(catalog, die, others, True)
        builders[die] = _episode_builder(catalog, die, scores[die], features, reward)
        norm_rows.append(builders[die]().observation())
    agent = DQNAgent(config)
    agent.fit_norm(norm_rows)
    rng = np.random.default_rng(config.seed)
    for _pass in range(config.episodes_per_die):
        for die in history:
            train_episode(agent, builders[die](), rng)
    agent.freeze()
    return agent


def holdout_order(
    agent: DQNAgent,
    catalog: Catalog,
    holdout: int,
    history: list[int],
    reward: RewardConfig,
) -> tuple[list[int], np.ndarray, np.ndarray]:
    features, scores = holdout_forest(catalog, holdout, history)
    order = rollout(agent, make_episode(catalog, holdout, scores, features, reward))
    columns = historical_columns(features)
    return order, scores, np.column_stack([columns["historical_count"], columns["historical_rate"]])


def load_bandit_orders(path: Path) -> dict[int, list[int]]:
    """Primary ridge-bandit orders from an existing report. This does not train."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    orders: dict[int, list[int]] = {}
    for fold in payload.get("folds", []):
        order = fold.get("primary_order")
        if not order:
            continue
        orders[int(fold["fold"])] = [int(pattern_id) for pattern_id in order]
    return orders


def _aggregate(rows: list[dict], policy: str) -> dict:
    from rl.evaluate import summarize_policy

    packed = []
    for row in rows:
        scored = dict(row["scores"][policy])
        scored["discovery_eligible"] = scored["discovery_eligible"]
        packed.append(scored)
    return summarize_policy(packed)


def _paired(rows: list[dict], candidate: str, seed: int) -> dict:
    compared = {}
    for metric in (
        "patterns_to_50pct",
        "patterns_to_first",
        "precision_at_10",
        "recall_at_10",
        "curve_area",
    ):
        usable = rows
        if metric != "precision_at_10":
            usable = [
                row
                for row in rows
                if row["scores"][candidate]["discovery_eligible"]
                and row["scores"][candidate][metric] is not None
                and row["scores"]["random_forest_static"][metric] is not None
            ]
        diffs = [
            float(row["scores"][candidate][metric]) - float(row["scores"]["random_forest_static"][metric])
            for row in usable
        ]
        block = paired_summary(diffs, metric in LOWER_IS_BETTER)
        block["mean_candidate_minus_rf"] = block["mean_rl_minus_rf"]
        block["ci95_bootstrap"] = paired_bootstrap(diffs, seed)
        block["per_die"] = [
            {"fold": row["fold"], "die_key": row["die_key"], "diff": diff}
            for row, diff in zip(usable, diffs)
        ]
        compared[metric] = block
    return compared


def production_decision(paired: dict) -> dict:
    """A favorable interval marks a follow-up only. The live policy is not switched."""
    block = paired.get("patterns_to_50pct", {})
    interval = block.get("ci95_bootstrap") or block.get("ci95_normal")
    mean = block.get("mean_candidate_minus_rf")
    favorable = mean is not None and interval is not None and mean < 0 and interval[1] < 0
    if favorable:
        status = "follow_up_only"
        reason = (
            "The paired patterns-to-50% interval lies below zero on this run, so DQN "
            "needed fewer patterns than the frozen Random Forest ranking. That is not a "
            "production switch. The live dashboard stays on Random Forest."
        )
    else:
        status = "reject"
        reason = (
            "The paired patterns-to-50% interval does not show a reliable gain over the "
            "frozen Random Forest ranking. Keep the production Random Forest policy."
        )
    return {
        "live_policy": "random_forest",
        "replace_live_policy": False,
        "dqn_for_production": status,
        "reason": reason,
    }


def run_lodo(
    catalog: Catalog,
    config: DQNConfig | None = None,
    *,
    step_cost: float = PRIMARY_STEP_COST,
    bandit_orders: dict[int, list[int]] | None = None,
    max_folds: int | None = None,
    progress: Callable[[str], None] | None = None,
    checkpoint_dir: Path | None = None,
) -> dict:
    """One frozen DQN per held-out die. Bandit orders, when supplied, are not refit.

    When ``checkpoint_dir`` is set, a completed fold is stored before the next
    fold starts. A later call skips those files and reruns any fold that has
    no valid completed record. The October 26 console log is not read.
    """
    chosen = config or DQNConfig()
    reward = RewardConfig(PRIMARY_HIT_WEIGHT, step_cost)
    folds = lodo_partitions(catalog)
    if max_folds is not None:
        folds = folds[: int(max_folds)]
    identity = experiment_identity(catalog, chosen, step_cost, max_folds)
    recovered: dict[int, dict] = {}
    if checkpoint_dir is not None:
        directory = Path(checkpoint_dir)
        ensure_identity(directory, identity)
        recovered = load_completed_folds(directory, identity)
    rows: list[dict] = []
    completed_ids = sorted(recovered)
    if progress is not None and checkpoint_dir is not None:
        progress(f"dqn checkpoints recovered {len(recovered)} of {len(folds)}")
    for fold_number, (holdout, history) in enumerate(folds):
        position = fold_number + 1
        total = len(folds)
        remaining_after = total - position
        if holdout in recovered:
            rows.append(recovered[holdout])
            if progress is not None:
                progress(
                    f"dqn lodo fold {position}/{total} holdout {holdout} skipped "
                    f"recovered_checkpoint remaining_folds={remaining_after}"
                )
            continue
        if progress is not None:
            progress(f"dqn lodo fold {position}/{total} holdout {holdout} started")
        if checkpoint_dir is not None:
            write_status(
                Path(checkpoint_dir),
                identity,
                state="running",
                running_fold=holdout,
                last_completed_fold=completed_ids[-1] if completed_ids else None,
                completed_folds=completed_ids,
            )
        started = time.perf_counter()
        try:
            assert_fold_isolated(holdout, history)
            if holdout in history:
                raise AssertionError("held-out die is inside its training history")
            scores = cross_fit_scores(catalog, history)
            agent = train_fold(catalog, history, scores, reward, chosen)
            order, rf_scores, count_rate = holdout_order(agent, catalog, holdout, history, reward)
            labels = np.asarray(catalog.label[holdout])
            policies = {
                "dqn": order,
                "random_forest_static": baseline_orders(holdout, rf_scores, count_rate[:, 0], count_rate[:, 1])[
                    "random_forest_static"
                ],
                "random": baseline_orders(holdout, rf_scores, count_rate[:, 0], count_rate[:, 1])["random"],
            }
            if bandit_orders is not None and holdout in bandit_orders:
                saved = bandit_orders[holdout]
                if len(saved) == int(labels.shape[0]) and len(set(saved)) == len(saved):
                    policies["contextual_bandit"] = saved
            scored = {name: score_order(sequence, labels) for name, sequence in policies.items()}
            row = json_ready(
                {
                    "fold": holdout,
                    "die_key": str(catalog.die_key[holdout]),
                    "lot_directory": str(catalog.lot_directory[holdout]),
                    "history_size": len(history),
                    "orders": policies,
                    "scores": scored,
                    "learn_steps": agent.learn_steps,
                    "final_loss": agent.last_loss,
                    "elapsed_seconds": time.perf_counter() - started,
                }
            )
        except KeyboardInterrupt:
            if checkpoint_dir is not None:
                write_status(
                    Path(checkpoint_dir),
                    identity,
                    state="interrupted",
                    running_fold=holdout,
                    last_completed_fold=completed_ids[-1] if completed_ids else None,
                    completed_folds=completed_ids,
                    error=f"interrupted during holdout {holdout}",
                )
            raise
        except Exception as exc:
            if checkpoint_dir is not None:
                write_status(
                    Path(checkpoint_dir),
                    identity,
                    state="failed",
                    running_fold=holdout,
                    last_completed_fold=completed_ids[-1] if completed_ids else None,
                    completed_folds=completed_ids,
                    error=f"holdout {holdout}: {exc}",
                )
            raise
        rows.append(row)
        if checkpoint_dir is not None:
            save_completed_fold(Path(checkpoint_dir), identity, row)
            completed_ids.append(holdout)
            write_status(
                Path(checkpoint_dir),
                identity,
                state="running",
                running_fold=None,
                last_completed_fold=holdout,
                completed_folds=completed_ids,
            )
        elapsed = row["elapsed_seconds"]
        if progress is not None:
            progress(
                f"dqn lodo fold {position}/{total} holdout {holdout} completed "
                f"elapsed_seconds={elapsed:.3f} remaining_folds={remaining_after}"
            )
    if checkpoint_dir is not None:
        write_status(
            Path(checkpoint_dir),
            identity,
            state="idle",
            running_fold=None,
            last_completed_fold=completed_ids[-1] if completed_ids else None,
            completed_folds=sorted(completed_ids),
        )
    present = ["dqn", "random_forest_static", "random"]
    if any("contextual_bandit" in row["scores"] for row in rows):
        present.append("contextual_bandit")
    paired = {name: _paired(rows, name, chosen.seed) for name in present if name != "random_forest_static"}
    return {
        "algorithm": "deep_q_network",
        "gamma": chosen.gamma,
        "hidden": chosen.hidden,
        "learning_rate": chosen.learning_rate,
        "batch_size": chosen.batch_size,
        "replay_capacity": chosen.replay_capacity,
        "episodes_per_die": chosen.episodes_per_die,
        "epsilon_start": chosen.epsilon_start,
        "epsilon_end": chosen.epsilon_end,
        "epsilon_decay_steps": chosen.epsilon_decay_steps,
        "target_update_interval": chosen.target_update_interval,
        "seed": chosen.seed,
        "step_cost": step_cost,
        "hit_weight": PRIMARY_HIT_WEIGHT,
        "discount_gamma": chosen.gamma,
        "dies": len(rows),
        "policies": {name: _aggregate(rows, name) for name in present},
        "paired_vs_random_forest_static": paired,
        "decision": production_decision(paired["dqn"]),
        "folds": [
            {
                "fold": row["fold"],
                "die_key": row["die_key"],
                "lot_directory": row["lot_directory"],
                "learn_steps": row["learn_steps"],
                "final_loss": row["final_loss"],
                "scores": row["scores"],
                "dqn_order": row["orders"]["dqn"],
            }
            for row in rows
        ],
    }


def json_ready(value):
    """Convert NumPy values so the DQN report can be written as JSON."""
    if isinstance(value, dict):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(item) for item in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.floating):
        number = float(value)
        return number if np.isfinite(number) else None
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    return value


def render_report(results: dict) -> str:
    """Markdown summary. It does not claim a production change."""
    decision = results["decision"]
    lines = [
        "# Offline Deep Q-Network",
        "",
        "Isolated leave-one-die-out experiment. The live dashboard policy is unchanged.",
        "",
        f"Decision: {decision['dqn_for_production']}. {decision['reason']}",
        "",
        "## Configuration",
        "",
        f"- Network: shared ReLU hidden layer of width {results['hidden']}, one Q value per pattern.",
        f"- Gamma {results['gamma']}, learning rate {results['learning_rate']}, batch {results['batch_size']}.",
        f"- Replay capacity {results['replay_capacity']}, target update every {results['target_update_interval']} steps.",
        f"- Epsilon {results['epsilon_start']} to {results['epsilon_end']} over {results['epsilon_decay_steps']} steps.",
        f"- Episodes per training die: {results['episodes_per_die']}. Seed {results['seed']}.",
        f"- Reward: {results['hit_weight']} * structured_label - {results['step_cost']}.",
        "",
        "The structured label is used only after the action, as the reward, and for scoring a finished order. It is not a state feature.",
        "",
        "Paired differences are DQN (or the named baseline) minus frozen Random Forest. The bootstrap resamples dies with replacement and treats them as exchangeable. With 54 dies, and fewer discovery-eligible dies, that interval is approximate and dies in the same lot are not independent.",
        "",
        "## Means",
        "",
        "| Policy | Patterns to 50% | Precision@10 | Recall@10 | Curve area |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name, summary in results["policies"].items():
        lines.append(
            "| {name} | {p50} | {precision} | {recall} | {area} |".format(
                name=name,
                p50=_fmt(summary["patterns_to_50pct"]),
                precision=_fmt(summary["precision_at_10"]),
                recall=_fmt(summary["recall_at_10"]),
                area=_fmt(summary["curve_area"]),
            )
        )
    lines.extend(["", "## Paired difference versus Random Forest", ""])
    for name, block in results["paired_vs_random_forest_static"].items():
        primary = block["patterns_to_50pct"]
        lines.append(
            f"- {name} patterns_to_50pct: mean {primary['mean_candidate_minus_rf']}, "
            f"normal interval {primary['ci95_normal']}, bootstrap interval {primary['ci95_bootstrap']}, "
            f"n {primary['n']}."
        )
    lines.extend(
        [
            "",
            f"replace_live_policy: {str(decision['replace_live_policy']).lower()}.",
            "",
        ]
    )
    return "\n".join(lines)


def _fmt(block: dict) -> str:
    if block.get("mean") is None:
        return "n/a"
    return f"{block['mean']:.4f} (n={block['n']})"
