"""Scan raw logs and write reports/data_discovery.json.

This script does not modify raw logs and does not train a model.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from discovery.inventory import discover_dataset  # noqa: E402


def main() -> None:
    workers = 4
    if len(sys.argv) > 1:
        workers = int(sys.argv[1])
    discovered = discover_dataset(ROOT, workers=workers)
    payload = discovered["report"]
    payload["per_log"] = discovered["per_log"]
    destination = ROOT / "reports" / "data_discovery.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    dataset = payload["dataset"]
    print(
        f"logs={dataset['log_count']} lots={dataset['lot_count']} "
        f"compares={dataset['total_compare_records']} -> {destination}"
    )


if __name__ == "__main__":
    main()
