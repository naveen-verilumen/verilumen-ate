"""Write Phase 2 target and leakage JSON. Does not train."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from specification.phase2_analysis import analyze  # noqa: E402


def main() -> None:
    target, leakage = analyze(ROOT)
    reports = ROOT / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "phase2_target_analysis.json").write_text(
        json.dumps(target, indent=2), encoding="utf-8"
    )
    (reports / "phase2_leakage_analysis.json").write_text(
        json.dumps(leakage, indent=2), encoding="utf-8"
    )
    print(
        f"positives={target['positives']} negatives={target['negatives']} "
        f"gap={target['separation']['gap_holds']}"
    )


if __name__ == "__main__":
    main()
