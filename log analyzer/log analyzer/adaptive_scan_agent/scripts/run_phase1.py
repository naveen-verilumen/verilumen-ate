"""Run Phase 1 dataset discovery, validation, and aggregation."""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from analysis.phase1 import run_phase1, write_phase1_tables  # noqa: E402
from analysis.reporting import write_reports  # noqa: E402
from utils.config import load_dataset_config  # noqa: E402


def main() -> int:
    started = time.perf_counter()
    contract, raw_root = load_dataset_config(ROOT / "configs" / "dataset.yaml")

    def progress(index: int, total: int, ref) -> None:
        print(f"[{index}/{total}] {ref.lot_id}/{ref.die_id}", flush=True)

    result = run_phase1(raw_root, contract, progress=progress)
    outputs = write_phase1_tables(result, ROOT / "data" / "processed")
    json_path, md_path = write_reports(result, ROOT / "reports", outputs)
    elapsed = time.perf_counter() - started
    good = sum(ref.die_type == "GOOD" for ref in result.refs)
    fail = sum(ref.die_type == "FAIL" for ref in result.refs)
    records = sum(scan.records_accepted for scan in result.scans)
    print(f"status={ 'pass' if result.ok else 'fail' }")
    print(f"lots={len({ref.lot_id for ref in result.refs})} dies={len(result.refs)} good={good} fail={fail}")
    print(f"pattern_rows={len(result.pattern_rows)} records={records}")
    print(f"report={md_path}")
    print(f"json={json_path}")
    print(f"elapsed_seconds={elapsed:.1f}")
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
