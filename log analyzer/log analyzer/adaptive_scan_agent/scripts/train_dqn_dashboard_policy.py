"""Train one experimental DQN for the dashboard and score a fixed holdout.

The holdout is every catalog die whose key is DIE_06. Those dies are excluded
from forest cross-fit, state-norm fitting, and DQN updates. This does not
rerun the 54-fold evaluation and does not write reports/dqn_results.json or
reports/dqn_checkpoints/.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import numpy as np

from ml.phase3_data import load_catalog
from rl.evaluate import baseline_orders, paired_summary, score_order
from rl.reward import PRIMARY_HIT_WEIGHT, PRIMARY_REWARD, PRIMARY_STEP_COST
from rl_dqn.agent import DQNConfig
from rl_dqn.evaluate import holdout_order, train_fold
from rl_dqn.inference import MODEL_VERSION, holdout_indices, load_dashboard_agent, policy_directory
from rl_dqn.state import STATE_FEATURES

LOWER_IS_BETTER = {"patterns_to_50pct"}


def _paired(rows: list[dict], candidate: str, baseline: str, metric: str) -> dict:
    usable = rows
    if metric != "precision_at_10":
        usable = [
            row
            for row in rows
            if row[candidate]["discovery_eligible"]
            and row[candidate][metric] is not None
            and row[baseline][metric] is not None
        ]
    diffs = [float(row[candidate][metric]) - float(row[baseline][metric]) for row in usable]
    block = paired_summary(diffs, metric in LOWER_IS_BETTER)
    block["mean_candidate_minus_baseline"] = block["mean_rl_minus_rf"]
    block["baseline"] = baseline
    block["candidate"] = candidate
    return block


def _mean(rows: list[dict], policy: str, metric: str) -> dict:
    if metric == "precision_at_10":
        values = [float(row[policy][metric]) for row in rows]
    else:
        values = [
            float(row[policy][metric])
            for row in rows
            if row[policy]["discovery_eligible"] and row[policy][metric] is not None
        ]
    if not values:
        return {"n": 0, "mean": None}
    return {"n": len(values), "mean": float(np.mean(values))}


def main() -> None:
    catalog = load_catalog()
    train, holdout = holdout_indices(list(catalog.die_key))
    for index in holdout:
        if index in train:
            raise AssertionError("holdout die entered training")
    print(f"training dies {len(train)} holdout dies {len(holdout)}", flush=True)
    from rl.evaluate import cross_fit_scores

    scores = cross_fit_scores(catalog, train)
    if set(scores) != set(train):
        raise AssertionError("cross-fit scored a die outside the training split")
    config = DQNConfig()
    agent = train_fold(catalog, train, scores, PRIMARY_REWARD, config)
    folder = policy_directory(ROOT)
    folder.mkdir(parents=True, exist_ok=True)
    model_path = folder / "model.npz"
    agent.save(str(model_path))
    metadata = {
        "model_version": MODEL_VERSION,
        "algorithm": "existing numpy DQN",
        "state_features": list(STATE_FEATURES),
        "seed": config.seed,
        "gamma": config.gamma,
        "hidden": config.hidden,
        "episodes_per_die": config.episodes_per_die,
        "reward": {"hit_weight": PRIMARY_HIT_WEIGHT, "step_cost": PRIMARY_STEP_COST},
        "pattern_count": int(catalog.label.shape[1]),
        "catalog_dies": int(catalog.n_dies),
        "train_indices": train,
        "holdout_indices": holdout,
        "holdout_rule": "every catalog die_key DIE_06 is held out before training",
        "holdout_dies": [
            {"index": index, "lot_key": str(catalog.lot_key[index]), "die_key": str(catalog.die_key[index])}
            for index in holdout
        ],
        "source_note": (
            "New dashboard policy. The 54-fold LODO weights were not saved and were not reconstructed."
        ),
        "norm_fit": "pre-execution observations of training dies only",
        "live_policy": "random_forest",
        "replace_live_policy": False,
    }
    (folder / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    probe_die = train[0]
    from ml.phase3_data import features_for_patterns
    from rl.evaluate import make_episode

    others = [index for index in train if index != probe_die]
    probe = make_episode(
        catalog,
        probe_die,
        scores[probe_die],
        features_for_patterns(catalog, probe_die, others, True),
        PRIMARY_REWARD,
    ).observation()
    before = agent.q_values(probe)
    restored = load_dashboard_agent(folder)
    if restored is None:
        raise RuntimeError("saved DQN policy could not be loaded")
    loaded, _meta = restored
    after = loaded.q_values(probe)
    if not np.allclose(before, after):
        raise AssertionError("reloaded DQN Q-values do not match the trained network")
    print("reloaded Q-values match", flush=True)

    rows = []
    for index in holdout:
        order, rf_scores, hist = holdout_order(loaded, catalog, index, train, PRIMARY_REWARD)
        baselines = baseline_orders(index, rf_scores, hist[:, 0], hist[:, 1])
        labels = catalog.label[index]
        row = {
            "index": index,
            "lot_key": str(catalog.lot_key[index]),
            "die_key": str(catalog.die_key[index]),
            "dqn": score_order(order, labels),
            "random_forest_static": score_order(baselines["random_forest_static"], labels),
            "random": score_order(baselines["random"], labels),
        }
        rows.append(row)
        print(f"holdout {row['lot_key']} {row['die_key']} positives {row['dqn']['positives']}", flush=True)
    metrics = ("patterns_to_50pct", "precision_at_10", "recall_at_10", "curve_area")
    summary = {
        "model_version": MODEL_VERSION,
        "live_policy": "random_forest",
        "replace_live_policy": False,
        "holdout_rule": metadata["holdout_rule"],
        "holdout_dies": len(rows),
        "means": {
            policy: {metric: _mean(rows, policy, metric) for metric in metrics}
            for policy in ("dqn", "random_forest_static", "random")
        },
        "paired_vs_random_forest": {metric: _paired(rows, "dqn", "random_forest_static", metric) for metric in metrics},
        "paired_vs_random": {metric: _paired(rows, "dqn", "random", metric) for metric in metrics},
        "dies": rows,
        "note": (
            "Small holdout of DIE_06 from each lot. This is not the 54-fold LODO result. "
            "A ranking from the loaded network is not evidence that DQN is better than Random Forest."
        ),
    }
    (folder / "evaluation.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (folder / "evaluation.md").write_text(_markdown(summary), encoding="utf-8")
    print(f"wrote {folder}", flush=True)


def _fmt(value: object) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def _markdown(summary: dict) -> str:
    lines = [
        "# Dashboard DQN holdout",
        "",
        summary["note"],
        "",
        f"Model version: {summary['model_version']}. Production policy remains Random Forest.",
        "",
        "| Policy | Patterns to 50% | Precision@10 | Recall@10 | Discovery-curve area |",
        "| --- | --- | --- | --- | --- |",
    ]
    labels = {
        "dqn": "DQN",
        "random_forest_static": "Random Forest",
        "random": "Random order",
    }
    for policy, label in labels.items():
        means = summary["means"][policy]
        lines.append(
            "| {label} | {p50} (n={p50n}) | {prec} (n={precn}) | {rec} (n={recn}) | {area} (n={arean}) |".format(
                label=label,
                p50=_fmt(means["patterns_to_50pct"]["mean"]),
                p50n=means["patterns_to_50pct"]["n"],
                prec=_fmt(means["precision_at_10"]["mean"]),
                precn=means["precision_at_10"]["n"],
                rec=_fmt(means["recall_at_10"]["mean"]),
                recn=means["recall_at_10"]["n"],
                area=_fmt(means["curve_area"]["mean"]),
                arean=means["curve_area"]["n"],
            )
        )
    lines.extend(["", "## Paired DQN minus Random Forest", ""])
    for metric, block in summary["paired_vs_random_forest"].items():
        lines.append(
            f"- {metric}: mean { _fmt(block['mean_candidate_minus_baseline']) }, "
            f"n={block['n']}, normal interval {block['ci95_normal']}, "
            f"DQN better {block['rl_better']}, tie {block['ties']}, baseline better {block['rf_better']}"
        )
    lines.extend(["", "## Paired DQN minus random order", ""])
    for metric, block in summary["paired_vs_random"].items():
        lines.append(
            f"- {metric}: mean { _fmt(block['mean_candidate_minus_baseline']) }, "
            f"n={block['n']}, normal interval {block['ci95_normal']}, "
            f"DQN better {block['rl_better']}, tie {block['ties']}, baseline better {block['rf_better']}"
        )
    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
