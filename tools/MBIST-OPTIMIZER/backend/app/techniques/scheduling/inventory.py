"""Memory inventory used by Technique 1. Rows come from memories.csv and are not rewritten."""

from __future__ import annotations

import numpy as np
import pandas as pd

NUMERIC_FEATURES = (
    "total_bits",
    "words",
    "width_bits",
    "ports",
    "test_clock_mhz",
    "test_power_mw",
    "march_ss_time_us",
    "x_mm",
    "y_mm",
    "spare_rows",
    "spare_cols",
    "has_repair",
)
CATEGORICAL_FEATURES = (
    "mem_type",
    "bitcell",
    "power_domain",
    "irdrop_zone",
    "controller_id",
)
REQUIRED_COLUMNS = ("mem_id", *NUMERIC_FEATURES, *CATEGORICAL_FEATURES)


class Inventory:
    """One row per memory, sorted by mem_id. Invalid rows are reported, not dropped."""

    def __init__(self, frame: pd.DataFrame) -> None:
        self.issues: list[str] = []
        missing = [column for column in REQUIRED_COLUMNS if column not in frame.columns]
        if missing:
            self.issues.append("Missing columns: " + ", ".join(missing))
            self._empty()
            return
        ordered = frame.sort_values("mem_id", kind="mergesort").reset_index(drop=True)
        mem_ids = [str(value).strip() for value in ordered["mem_id"].tolist()]
        if any(not value for value in mem_ids):
            self.issues.append("One or more mem_id values are blank.")
        if len(set(mem_ids)) != len(mem_ids):
            self.issues.append("Duplicate mem_id values are present. No row was dropped.")
        numeric = np.column_stack([_numeric_column(ordered[name]) for name in NUMERIC_FEATURES])
        if not np.isfinite(numeric).all():
            bad = [
                NUMERIC_FEATURES[index]
                for index in range(numeric.shape[1])
                if not np.isfinite(numeric[:, index]).all()
            ]
            self.issues.append("Non-finite or missing numeric values in: " + ", ".join(bad))
        duration = numeric[:, NUMERIC_FEATURES.index("march_ss_time_us")]
        power = numeric[:, NUMERIC_FEATURES.index("test_power_mw")]
        if np.isfinite(duration).any() and np.any(duration <= 0):
            self.issues.append("march_ss_time_us must be positive for every memory.")
        if np.isfinite(power).any() and np.any(power < 0):
            self.issues.append("test_power_mw must be non-negative. Negative values are not corrected.")
        self.mem_id = mem_ids
        self.duration_us = duration.astype(np.float64)
        self.power_mw = power.astype(np.float64)
        self.controller = ordered["controller_id"].astype(str).str.strip().tolist()
        self.zone = ordered["irdrop_zone"].astype(str).str.strip().tolist()
        self.domain = ordered["power_domain"].astype(str).str.strip().tolist()
        self.x_mm = numeric[:, NUMERIC_FEATURES.index("x_mm")].astype(np.float64)
        self.y_mm = numeric[:, NUMERIC_FEATURES.index("y_mm")].astype(np.float64)
        self.numeric = numeric.astype(np.float64)
        self.categories = {
            name: ordered[name].astype(str).str.strip().tolist() for name in CATEGORICAL_FEATURES
        }
        if any(not value for value in self.controller):
            self.issues.append("One or more controller_id values are blank.")

    def _empty(self) -> None:
        self.mem_id = []
        self.duration_us = np.zeros(0)
        self.power_mw = np.zeros(0)
        self.controller = []
        self.zone = []
        self.domain = []
        self.x_mm = np.zeros(0)
        self.y_mm = np.zeros(0)
        self.numeric = np.zeros((0, len(NUMERIC_FEATURES)))
        self.categories = {name: [] for name in CATEGORICAL_FEATURES}

    @property
    def n(self) -> int:
        return len(self.mem_id)

    @property
    def ok(self) -> bool:
        return not self.issues

    @property
    def serial_us(self) -> float:
        if self.n == 0 or not np.isfinite(self.duration_us).all():
            return float("nan")
        return float(self.duration_us.sum())

    def index_of(self, mem_id: str) -> int:
        try:
            return self.mem_id.index(mem_id)
        except ValueError as exc:
            raise KeyError(mem_id) from exc


def _numeric_column(series: pd.Series) -> np.ndarray:
    if series.dtype == bool:
        return series.astype(np.float64).to_numpy()
    converted = pd.to_numeric(series, errors="coerce").to_numpy(dtype=np.float64)
    return converted


def placement_block_reason(
    members: list[int],
    candidate: int,
    inventory: Inventory,
    power_cap_mw: float | None,
    controller_enabled: bool,
    zone_limits_mw: dict[str, float],
) -> str | None:
    """Return the enabled constraint that rejects this placement, or None."""
    if power_cap_mw is not None:
        total = float(inventory.power_mw[members].sum()) if members else 0.0
        total += float(inventory.power_mw[candidate])
        if total > power_cap_mw + 1e-9:
            return "power"
    if controller_enabled:
        used = {inventory.controller[index] for index in members}
        if inventory.controller[candidate] in used:
            return "controller"
    zone = inventory.zone[candidate]
    limit = zone_limits_mw.get(zone)
    if limit is not None:
        zone_power = float(inventory.power_mw[[index for index in members if inventory.zone[index] == zone]].sum()) if members else 0.0
        if zone_power + float(inventory.power_mw[candidate]) > limit + 1e-9:
            return "zone"
    return None


def fits_alone(
    index: int,
    inventory: Inventory,
    power_cap_mw: float | None,
    zone_limits_mw: dict[str, float],
) -> bool:
    return (
        placement_block_reason([], index, inventory, power_cap_mw, False, zone_limits_mw) is None
    )


def session_power(members: list[int], inventory: Inventory) -> float:
    if not members:
        return 0.0
    return float(inventory.power_mw[members].sum())


def session_duration(members: list[int], inventory: Inventory) -> float:
    if not members:
        return 0.0
    return float(inventory.duration_us[members].max())
