"""Die × pattern table and fold-safe historical features.

Historical statistics are computed from an explicit history index list.
The caller must omit the die being featurized and any held-out lot.
"""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from specification.phase2_contract import structured_target_from_record

N_PATTERNS = 200
N_VECTORS = 23
LOT_KEY_RE = re.compile(r"^(LOT_\d+)_")

# Encoding of historical_vector_ids_seen_on_structured_hits.
# One indicator per log vector id. This does not treat Vector as a scan chain.
VECTOR_FEATURE_COLUMNS = tuple(f"hist_vector_{vector_id}" for vector_id in range(1, N_VECTORS + 1))

BASE_FEATURE_COLUMNS = (
    "pattern_id",
    "historical_structured_failure_count",
    "historical_structured_failure_rate",
    "historical_structured_lot_count",
    "historical_mean_fail_records_on_structured_hits",
    *VECTOR_FEATURE_COLUMNS,
)

SAME_LOT_COLUMNS = (
    "same_lot_historical_structured_failure_count",
    "same_lot_historical_structured_failure_rate",
)


def feature_columns(include_same_lot: bool) -> tuple[str, ...]:
    if include_same_lot:
        return BASE_FEATURE_COLUMNS + SAME_LOT_COLUMNS
    return BASE_FEATURE_COLUMNS


@dataclass
class Catalog:
    """Arrays aligned by die index and pattern index 0..199 (pattern_id 1..200)."""

    lot_directory: list[str]
    lot_key: list[str]
    die_key: list[str]
    die_filename: list[str]
    die_label: list[str]
    label: np.ndarray
    fail_records: np.ndarray
    vector_mask: np.ndarray

    @property
    def n_dies(self) -> int:
        return int(self.label.shape[0])

    def die_indices_in_lot(self, lot_directory: str) -> list[int]:
        return [index for index, name in enumerate(self.lot_directory) if name == lot_directory]


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def load_catalog(root: Path | None = None, ground_truth: Path | None = None) -> Catalog:
    from ml.dataset_paths import reject_obsolete_junction, resolve_ground_truth

    base = root or project_root()
    truth_path = Path(ground_truth) if ground_truth is not None else resolve_ground_truth(base)
    reject_obsolete_junction(truth_path if truth_path.name != "ground_truth.json" else truth_path.parent)
    truth = json.loads(truth_path.read_text(encoding="utf-8"))
    path = base / "data" / "processed" / "pattern_level.csv"
    grouped: dict[tuple[str, str], dict[int, tuple[int, int]]] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            lot_directory = row["lot_id"]
            die_filename = row["die_id"]
            pattern_id = int(row["pattern_id"])
            fail_records = int(row["fail_records"])
            mask = 0
            raw_vectors = row.get("failing_vector_ids") or ""
            if raw_vectors:
                for part in raw_vectors.split("|"):
                    vector_id = int(part)
                    if not 1 <= vector_id <= N_VECTORS:
                        raise ValueError(f"vector id {vector_id} is outside 1..{N_VECTORS}")
                    mask |= 1 << (vector_id - 1)
            grouped.setdefault((lot_directory, die_filename), {})[pattern_id] = (fail_records, mask)

    order = sorted(grouped)
    label = np.zeros((len(order), N_PATTERNS), dtype=np.int8)
    fail_records = np.zeros((len(order), N_PATTERNS), dtype=np.float64)
    vector_mask = np.zeros((len(order), N_PATTERNS), dtype=np.uint32)
    lot_directory: list[str] = []
    lot_key: list[str] = []
    die_key: list[str] = []
    die_filename: list[str] = []
    die_label: list[str] = []

    for index, (directory, filename) in enumerate(order):
        match = LOT_KEY_RE.match(directory)
        if match is None:
            raise ValueError(f"lot directory is not LOT_<n>_<name>: {directory}")
        number = filename.split("_")[1]
        gt_die = f"DIE_{number}"
        body = truth[directory][gt_die]
        lot_directory.append(directory)
        lot_key.append(match.group(1))
        die_key.append(gt_die)
        die_filename.append(filename)
        die_label.append(str(body["source_die"]))
        patterns = grouped[(directory, filename)]
        if set(patterns) != set(range(1, N_PATTERNS + 1)):
            raise ValueError(f"{directory}/{filename} does not have pattern ids 1..200")
        for pattern_id in range(1, N_PATTERNS + 1):
            slot = pattern_id - 1
            label[index, slot] = structured_target_from_record(body, pattern_id)
            fail_records[index, slot], vector_mask[index, slot] = patterns[pattern_id]
    return Catalog(
        lot_directory=lot_directory,
        lot_key=lot_key,
        die_key=die_key,
        die_filename=die_filename,
        die_label=die_label,
        label=label,
        fail_records=fail_records,
        vector_mask=vector_mask,
    )


def features_for_patterns(
    catalog: Catalog,
    die_index: int,
    history: list[int],
    include_same_lot: bool,
) -> np.ndarray:
    """Feature matrix of shape (200, n_features) for one die.

    ``history`` must not contain ``die_index``. Same-lot columns, when
    requested, use only history dies from the same lot directory.
    """
    if die_index in history:
        raise ValueError("target die is inside its own historical feature set")
    if not history:
        raise ValueError("historical features require at least one history die")

    columns = feature_columns(include_same_lot)
    matrix = np.zeros((N_PATTERNS, len(columns)), dtype=np.float64)
    names = {name: position for position, name in enumerate(columns)}
    matrix[:, names["pattern_id"]] = np.arange(1, N_PATTERNS + 1)

    _write_history_block(
        catalog,
        matrix,
        names,
        history,
        count_name="historical_structured_failure_count",
        rate_name="historical_structured_failure_rate",
        lot_name="historical_structured_lot_count",
        mean_name="historical_mean_fail_records_on_structured_hits",
        write_vectors=True,
    )
    if include_same_lot:
        lot = catalog.lot_directory[die_index]
        same_lot = [index for index in history if catalog.lot_directory[index] == lot]
        if same_lot:
            _write_history_block(
                catalog,
                matrix,
                names,
                same_lot,
                count_name="same_lot_historical_structured_failure_count",
                rate_name="same_lot_historical_structured_failure_rate",
                lot_name=None,
                mean_name=None,
                write_vectors=False,
            )
        else:
            matrix[:, names["same_lot_historical_structured_failure_count"]] = 0.0
            matrix[:, names["same_lot_historical_structured_failure_rate"]] = np.nan
    return matrix


def _write_history_block(
    catalog: Catalog,
    matrix: np.ndarray,
    names: dict[str, int],
    history: list[int],
    count_name: str,
    rate_name: str,
    lot_name: str | None,
    mean_name: str | None,
    write_vectors: bool,
) -> None:
    labels = catalog.label[history]
    count = labels.sum(axis=0).astype(np.float64)
    matrix[:, names[count_name]] = count
    matrix[:, names[rate_name]] = count / len(history)
    if lot_name is not None:
        lot_hits = np.zeros(N_PATTERNS, dtype=np.float64)
        seen_lots: dict[str, np.ndarray] = {}
        for index in history:
            lot = catalog.lot_directory[index]
            hit = catalog.label[index].astype(bool)
            if lot not in seen_lots:
                seen_lots[lot] = hit.copy()
            else:
                seen_lots[lot] |= hit
        for hit in seen_lots.values():
            lot_hits += hit.astype(np.float64)
        matrix[:, names[lot_name]] = lot_hits
    if mean_name is not None:
        weighted = (catalog.fail_records[history] * labels).sum(axis=0)
        mean = np.full(N_PATTERNS, np.nan, dtype=np.float64)
        positive = count > 0
        mean[positive] = weighted[positive] / count[positive]
        matrix[:, names[mean_name]] = mean
    if write_vectors:
        seen = np.zeros(N_PATTERNS, dtype=np.uint32)
        for index in history:
            hit = catalog.label[index].astype(bool)
            seen[hit] |= catalog.vector_mask[index, hit]
        for vector_id in range(1, N_VECTORS + 1):
            bit = np.uint32(1 << (vector_id - 1))
            matrix[:, names[f"hist_vector_{vector_id}"]] = ((seen & bit) != 0).astype(np.float64)
