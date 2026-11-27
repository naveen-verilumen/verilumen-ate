"""Score existing LODO orders for patterns-to-first-structured-failure."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from evaluation.first_structured_failure import run_first_structured_failure_evaluation


def main() -> None:
    payload = run_first_structured_failure_evaluation(ROOT)
    if payload["production_policy_unchanged"] != "ml_adaptive":
        raise SystemExit("production policy changed")
    if payload["positive_dies"] != 27:
        raise SystemExit(f"expected 27 positive dies, found {payload['positive_dies']}")
    print("positive dies", payload["positive_dies"], flush=True)
    for method, summary in payload["methods"].items():
        print(
            method,
            f"mean {summary['mean']:.4f}",
            f"median {summary['median']:.4f}",
            f"std {summary['std']:.4f}",
            f"min {summary['min']}",
            f"max {summary['max']}",
            f"n {summary['dies_evaluated']}",
            flush=True,
        )
    for sentence in payload["interpretation"]:
        print(sentence, flush=True)


if __name__ == "__main__":
    main()
