"""Run the isolated DQN leave-one-die-out experiment.

This script does not train the ridge bandit and does not write its reports.
``--max-folds`` is a smoke limit. A partial fold count is not a research result.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ml.phase3_data import load_catalog  # noqa: E402
from rl_dqn.agent import DQNConfig  # noqa: E402
from rl_dqn.evaluate import json_ready, load_bandit_orders, render_report, run_lodo  # noqa: E402


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Offline DQN leave-one-die-out. Does not change the live agent.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--episodes-per-die", type=int, default=1)
    parser.add_argument("--max-folds", type=int, default=None)
    parser.add_argument("--bandit-report", type=Path, default=ROOT / "reports" / "rl_policy_results.json")
    parser.add_argument(
        "--checkpoint-dir",
        type=Path,
        default=None,
        help="Per-fold results. The default full run uses reports/dqn_checkpoints.",
    )
    args = parser.parse_args()
    catalog = load_catalog(ROOT)
    orders = load_bandit_orders(args.bandit_report) if args.bandit_report.is_file() else None
    config = DQNConfig(seed=args.seed, episodes_per_die=args.episodes_per_die)
    if args.checkpoint_dir is not None:
        checkpoint_dir = args.checkpoint_dir
    elif args.max_folds is None:
        checkpoint_dir = ROOT / "reports" / "dqn_checkpoints"
    else:
        checkpoint_dir = ROOT / "reports" / "dqn_smoke_checkpoints"
    results = run_lodo(
        catalog,
        config,
        bandit_orders=orders,
        max_folds=args.max_folds,
        checkpoint_dir=checkpoint_dir,
        progress=lambda message: print(message, flush=True),
    )
    results["partial"] = args.max_folds is not None
    expected = catalog.n_dies if args.max_folds is None else int(args.max_folds)
    fold_ids = [row["fold"] for row in results["folds"]]
    if results["dies"] != expected or fold_ids != list(range(expected)):
        raise SystemExit("refusing to write a DQN report because a held-out fold is missing or repeated")
    if args.max_folds is not None:
        out_json = ROOT / "reports" / "dqn_smoke_results.json"
        out_md = ROOT / "reports" / "dqn_smoke_report.md"
    else:
        out_json = ROOT / "reports" / "dqn_results.json"
        out_md = ROOT / "reports" / "dqn_report.md"
    out_json.write_text(json.dumps(json_ready(results), indent=2) + "\n", encoding="utf-8")
    out_md.write_text(render_report(results), encoding="utf-8")
    print(out_json, flush=True)
    print(results["decision"]["dqn_for_production"], flush=True)


if __name__ == "__main__":
    main()
