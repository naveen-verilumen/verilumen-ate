"""Run the offline tempered Naive Bayes evaluation."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from evaluation.tempered_nb import TAUS, run_tempered_nb_evaluation, tau_key


def main() -> None:
    payload = run_tempered_nb_evaluation(ROOT)
    if payload["production_policy_unchanged"] != "ml_adaptive":
        raise SystemExit("production policy changed")
    if not payload["reproduction"]["matches_archived_within_rounding"]:
        raise SystemExit("tau = 1 did not reproduce the archived patterns-to-50% figure")
    for tau in TAUS:
        row = payload["variants"][tau_key(tau)]
        print(
            tau_key(tau),
            f"to50 {row['patterns_to_50pct']:.2f}",
            f"first {row['patterns_to_first_structured_failure']:.2f}",
            flush=True,
        )


if __name__ == "__main__":
    main()
