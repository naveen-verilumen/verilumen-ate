"""Run the offline random-forest feature ablation."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from evaluation.rf_feature_ablation import VARIANTS, run_rf_feature_ablation


def main() -> None:
    payload = run_rf_feature_ablation(ROOT)
    if payload["production_policy_unchanged"] != "ml_adaptive":
        raise SystemExit("production policy changed")
    if not payload["reproduction"]["matches_archived_within_rounding"]:
        raise SystemExit("FULL ablation did not reproduce the archived patterns-to-50% figure")
    for variant in VARIANTS:
        row = payload["variants"][variant]
        print(
            variant,
            f"p5 {row['precision_at_5']:.3f}",
            f"to50 {row['patterns_to_50pct']:.2f}",
            f"first {row['patterns_to_first_structured_failure']:.2f}",
            flush=True,
        )


if __name__ == "__main__":
    main()
