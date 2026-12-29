"""Small calculations shared by validation, summaries, and technique profiles."""

import numpy as np
import pandas as pd

from app.data.schema import DIE_TIME_COLUMNS


def json_number(value: float, digits: int = 3) -> float:
    return round(float(value), digits)


def duplicate_die_memory(events: pd.DataFrame) -> tuple[int, int, list[str]]:
    grouped = events.groupby(["die_id", "mem_id"], sort=False).size()
    repeated = grouped[grouped > 1]
    keys = [f"{die_id} / {mem_id} ×{int(count)}" for (die_id, mem_id), count in repeated.items()]
    return int(len(repeated)), int(repeated.sum()) if len(repeated) else 0, keys


def column_gap(frame: pd.DataFrame, expected: list[str]) -> tuple[list[str], list[str]]:
    actual = list(frame.columns)
    missing = [col for col in expected if col not in actual]
    unexpected = [col for col in actual if col not in expected]
    return missing, unexpected


def march_cycle_formula_holds(memories: pd.DataFrame) -> bool:
    expected = 22 * memories["words"] * 2 * memories["ports"]
    return bool((memories["march_ss_cycles"] == expected).all())


def march_time_formula_holds(memories: pd.DataFrame) -> bool:
    expected = (memories["march_ss_cycles"] / memories["test_clock_mhz"]).round(2)
    return bool(np.allclose(memories["march_ss_time_us"], expected))


def repair_time_formula_holds(dies: pd.DataFrame) -> bool:
    expected = (
        60
        + 30 * (dies["march_failing_mems"] > 0).astype(int)
        + 6 * np.minimum(dies["march_failing_mems"], 5)
    )
    return bool(np.allclose(dies["t_repair_ms"].astype(float), expected.astype(float)))


def total_time_is_component_sum(dies: pd.DataFrame) -> bool:
    summed = dies[list(DIE_TIME_COLUMNS)].sum(axis=1).round(1)
    return bool(np.allclose(dies["t_total_baseline_ms"], summed))


def final_bin_matches_priority(dies: pd.DataFrame) -> bool:
    expected = np.select(
        [
            ~dies["scan_pass"],
            dies["unrepairable"],
            dies["retention_fail"],
            dies["dynamic_fault_fail"],
            dies["vmin_corner_only_fail"],
            dies["march_failing_mems"] > 0,
        ],
        [
            "FAIL_SCAN",
            "FAIL_UNREPAIRABLE",
            "FAIL_RETENTION",
            "FAIL_DYNAMIC",
            "FAIL_VMIN_CORNER",
            "PASS_REPAIRED",
        ],
        default="PASS",
    )
    return bool((dies["final_bin"].to_numpy() == expected).all())


def dies_missing_events(dies: pd.DataFrame, events: pd.DataFrame, flag: str) -> int:
    seen = set(events["die_id"])
    selected = dies.loc[dies[flag].astype(bool), "die_id"]
    return int((~selected.isin(seen)).sum())
