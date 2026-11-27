"""Write the offline paired comparison of Frequency + NB and RF + NB."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from evaluation.paired_policy_comparison import run_paired_policy_comparison


def main() -> None:
    payload = run_paired_policy_comparison(ROOT)
    if payload["production_policy_unchanged"] != "ml_adaptive":
        raise SystemExit("production policy changed")
    if payload["positive_dies"] != 27:
        raise SystemExit(f"expected 27 positive dies, found {payload['positive_dies']}")
    for name, summary in payload["metrics"].items():
        print(
            name,
            f"mean {summary['mean_difference']:.4f}",
            f"median {summary['median_difference']:.4f}",
            f"freq {summary['frequency_nb_wins']}",
            f"tie {summary['ties']}",
            f"rf {summary['rf_nb_wins']}",
            f"p {summary['wilcoxon_pvalue']:.6f}",
            f"ci [{summary['bootstrap_ci_low']:.4f}, {summary['bootstrap_ci_high']:.4f}]",
            flush=True,
        )
    answers = payload["answers"]
    print("frequency better first", answers["frequency_nb_significantly_better_for_first_failure"], flush=True)
    print("rf better 50", answers["rf_nb_significantly_better_for_50pct_discovery"], flush=True)
    print("remain", answers["rf_nb_should_remain_active_policy"], answers["reason"], flush=True)


if __name__ == "__main__":
    main()
