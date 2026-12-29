"""PMIC Dataset Ingestion Adapter for Technique 1.

Maps the PMIC-7A memory catalog (24 memories) into the standard Technique 1
Inventory representation and validates architectural constraints without
altering the legacy 1,200-row memories.csv dataset or loader.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from app.core.config import PROJECT_ROOT
from app.core.errors import DatasetLoadError
from app.techniques.scheduling.inventory import REQUIRED_COLUMNS, Inventory

# Default file locations relative to repository root
DEFAULT_PMIC_CATALOG_PATH = (
    PROJECT_ROOT / "data" / "PMIC Dataset" / "generated" / "memory_catalog.csv"
    if (PROJECT_ROOT / "data" / "PMIC Dataset" / "generated" / "memory_catalog.csv").is_file()
    else Path("data/PMIC Dataset/generated/memory_catalog.csv")
)
DEFAULT_PMIC_ARCH_CONFIG_PATH = (
    PROJECT_ROOT / "data" / "PMIC Dataset" / "config" / "pmic_memory_architecture.json"
    if (PROJECT_ROOT / "data" / "PMIC Dataset" / "config" / "pmic_memory_architecture.json").is_file()
    else Path("data/PMIC Dataset/config/pmic_memory_architecture.json")
)

# Verified PMIC-7A architectural entities
EXPECTED_MEMORY_COUNT = 24
EXPECTED_CONTROLLERS = frozenset({
    "CTRL_SRAM_0",
    "CTRL_SRAM_1",
    "CTRL_SEQ_0",
    "CTRL_ANA_0",
})
EXPECTED_POWER_DOMAINS = frozenset({
    "VDD_CORE",
    "VDD_AON",
    "VDD_IO_ANA",
})

# Complete mapping from memory_catalog.csv columns to Inventory schema
PMIC_TO_INVENTORY_COLUMN_MAP: dict[str, str] = {
    "memory_id": "mem_id",
    "memory_type": "mem_type",
    "word_width": "width_bits",
    "capacity_bits": "total_bits",
    "modeled_test_power_mw": "test_power_mw",
    "power_domain_id": "power_domain",
    "physical_x_mm": "x_mm",
    "physical_y_mm": "y_mm",
    "spare_row_count": "spare_rows",
    "spare_column_count": "spare_cols",
}


@dataclass(frozen=True)
class PMICCatalogValidationReport:
    is_valid: bool
    memory_count: int
    unique_mem_ids: int
    controllers_found: list[str]
    power_domains_found: list[str]
    controller_memory_counts: dict[str, int]
    domain_memory_counts: dict[str, int]
    total_serial_time_ms: float
    total_serial_time_us: float
    total_inventory_power_mw: float
    issues: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "memory_count": self.memory_count,
            "unique_mem_ids": self.unique_mem_ids,
            "controllers_found": self.controllers_found,
            "power_domains_found": self.power_domains_found,
            "controller_memory_counts": self.controller_memory_counts,
            "domain_memory_counts": self.domain_memory_counts,
            "total_serial_time_ms": self.total_serial_time_ms,
            "total_serial_time_us": self.total_serial_time_us,
            "total_inventory_power_mw": self.total_inventory_power_mw,
            "issues": self.issues,
        }


def validate_pmic_dataframe(df: pd.DataFrame) -> PMICCatalogValidationReport:
    """Validate that the mapped PMIC DataFrame satisfies all architectural constraints."""
    issues: list[str] = []

    # 1. Row count validation
    count = len(df)
    if count != EXPECTED_MEMORY_COUNT:
        issues.append(f"Expected exactly {EXPECTED_MEMORY_COUNT} memories, found {count}.")

    # 2. Check required Inventory columns
    missing_cols = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing_cols:
        issues.append(f"Missing required Inventory columns: {', '.join(missing_cols)}")

    # 3. Unique memory IDs
    mem_ids = df["mem_id"].astype(str).str.strip().tolist() if "mem_id" in df.columns else []
    unique_ids = len(set(mem_ids))
    if unique_ids != len(mem_ids):
        duplicates = [x for x in set(mem_ids) if mem_ids.count(x) > 1]
        issues.append(f"Duplicate memory IDs found: {duplicates}")

    # 4. Controller assignments
    ctrls = df["controller_id"].astype(str).str.strip().tolist() if "controller_id" in df.columns else []
    ctrl_set = set(ctrls)
    missing_ctrls = EXPECTED_CONTROLLERS - ctrl_set
    if missing_ctrls:
        issues.append(f"Missing expected controllers: {missing_ctrls}")
    extra_ctrls = ctrl_set - EXPECTED_CONTROLLERS
    if extra_ctrls:
        issues.append(f"Unexpected controllers found: {extra_ctrls}")

    # 5. Power domain assignments
    doms = df["power_domain"].astype(str).str.strip().tolist() if "power_domain" in df.columns else []
    dom_set = set(doms)
    missing_doms = EXPECTED_POWER_DOMAINS - dom_set
    if missing_doms:
        issues.append(f"Missing expected power domains: {missing_doms}")
    extra_doms = dom_set - EXPECTED_POWER_DOMAINS
    if extra_doms:
        issues.append(f"Unexpected power domains found: {extra_doms}")

    # 6. Durations and power values
    total_time_us = 0.0
    total_time_ms = 0.0
    total_power = 0.0
    if "march_ss_time_us" in df.columns:
        times = pd.to_numeric(df["march_ss_time_us"], errors="coerce")
        if (times <= 0).any():
            issues.append("Found non-positive or missing march_ss_time_us values.")
        total_time_us = float(times.sum())
        total_time_ms = total_time_us / 1000.0

    if "test_power_mw" in df.columns:
        powers = pd.to_numeric(df["test_power_mw"], errors="coerce")
        if (powers < 0).any():
            issues.append("Found negative or missing test_power_mw values.")
        total_power = float(powers.sum())

    ctrl_counts = {c: ctrls.count(c) for c in sorted(ctrl_set)}
    dom_counts = {d: doms.count(d) for d in sorted(dom_set)}

    return PMICCatalogValidationReport(
        is_valid=(len(issues) == 0),
        memory_count=count,
        unique_mem_ids=unique_ids,
        controllers_found=sorted(ctrl_set),
        power_domains_found=sorted(dom_set),
        controller_memory_counts=ctrl_counts,
        domain_memory_counts=dom_counts,
        total_serial_time_ms=round(total_time_ms, 5),
        total_serial_time_us=round(total_time_us, 2),
        total_inventory_power_mw=round(total_power, 3),
        issues=issues,
    )


def load_pmic_dataframe(path: Path | str | None = None) -> pd.DataFrame:
    """Load and adapt the PMIC memory catalog CSV to match the Inventory schema."""
    target_path = Path(path) if path is not None else DEFAULT_PMIC_CATALOG_PATH
    if not target_path.is_file() and not target_path.is_absolute():
        if (PROJECT_ROOT / target_path).is_file():
            target_path = PROJECT_ROOT / target_path
    if not target_path.is_file():
        raise DatasetLoadError(f"PMIC memory catalog not found at: {target_path}")

    try:
        raw_df = pd.read_csv(target_path)
    except Exception as exc:
        raise DatasetLoadError(f"Failed to read PMIC memory catalog at {target_path}: {exc}") from exc

    # Map column names to standard Inventory schema
    mapped_df = raw_df.rename(columns=PMIC_TO_INVENTORY_COLUMN_MAP)

    # Validate mapped structure
    report = validate_pmic_dataframe(mapped_df)
    if not report.is_valid:
        raise DatasetLoadError(
            f"PMIC memory catalog validation failed:\n" + "\n".join(report.issues)
        )

    return mapped_df


def load_pmic_inventory(path: Path | str | None = None) -> Inventory:
    """Load the PMIC memory catalog and return an authoritative, validated Inventory instance."""
    df = load_pmic_dataframe(path)
    inventory = Inventory(df)
    if not inventory.ok:
        raise DatasetLoadError(
            f"Inventory initialization failed for PMIC dataset: {inventory.issues}"
        )
    return inventory


def load_pmic_architecture_config(path: Path | str | None = None) -> dict[str, Any]:
    """Load and validate the PMIC architecture configuration JSON."""
    target_path = Path(path) if path is not None else DEFAULT_PMIC_ARCH_CONFIG_PATH
    if not target_path.is_file() and not target_path.is_absolute():
        if (PROJECT_ROOT / target_path).is_file():
            target_path = PROJECT_ROOT / target_path
    if not target_path.is_file():
        raise DatasetLoadError(f"PMIC architecture configuration not found at: {target_path}")

    try:
        with open(target_path, "r", encoding="utf-8") as f:
            config = json.load(f)
    except Exception as exc:
        raise DatasetLoadError(f"Failed to parse PMIC architecture JSON at {target_path}: {exc}") from exc

    # Validate required sections
    required_sections = ("power_architecture", "controllers", "timing_summary")
    missing_sections = [s for s in required_sections if s not in config]
    if missing_sections:
        raise DatasetLoadError(
            f"PMIC architecture config is missing required sections: {missing_sections}"
        )

    return config
