import inspect

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.techniques.march_selection.timing import (
    evaluate_algorithm,
    inventory_march_ss_agreement,
    logical_operations,
    march_c_minus_cycles,
    march_c_minus_time_us,
    march_ss_cycles,
    march_ss_time_us,
    mats_plus_cycles,
    mats_plus_time_us,
    width_changes_cycle_count,
)


@pytest.fixture(scope="module")
def memories() -> pd.DataFrame:
    return pd.read_csv(settings.data_dir / "memories.csv")


def test_mats_plus_and_march_c_minus_formulas_and_evaluation():
    assert "width" not in inspect.signature(mats_plus_cycles).parameters
    assert "width" not in inspect.signature(march_c_minus_cycles).parameters

    # Baseline 1 word, 1 port, 800 MHz
    assert mats_plus_cycles(1, 1) == 10
    assert mats_plus_time_us(1, 1, 800) == 0.01
    assert march_c_minus_cycles(1, 1) == 20
    assert march_c_minus_time_us(1, 1, 800) == 0.03
    assert march_ss_cycles(1, 1) == 44
    assert march_ss_time_us(1, 1, 800) == 0.06

    # Dual port and different word counts
    assert mats_plus_cycles(512, 1) == 5120
    assert mats_plus_cycles(512, 2) == 10240
    assert march_c_minus_cycles(512, 1) == 10240
    assert march_c_minus_cycles(512, 2) == 20480

    # Clock scaling and rounding
    assert mats_plus_time_us(512, 1, 800) == 6.40
    assert mats_plus_time_us(512, 1, 1600) == 3.20
    assert march_c_minus_time_us(512, 1, 800) == 12.80
    assert march_c_minus_time_us(512, 1, 1600) == 6.40

    mats = evaluate_algorithm("MATS+", 512, 2, 800)
    march_c = evaluate_algorithm("MarchC-", 512, 2, 800)
    assert mats.logical_operations == 5 * 512
    assert mats.reads == 2 * 512
    assert mats.writes == 3 * 512
    assert mats.cycles == 10240
    assert mats.execution_time_us == 12.80
    assert mats.timing_status == "verified_for_this_project"

    assert march_c.logical_operations == 10 * 512
    assert march_c.reads == 5 * 512
    assert march_c.writes == 5 * 512
    assert march_c.cycles == 20480
    assert march_c.execution_time_us == 25.60
    assert march_c.timing_status == "verified_for_this_project"


def test_timing_input_validation():
    for bad_words in (0, -1, -512):
        with pytest.raises(ValueError, match="words and ports must be positive"):
            mats_plus_cycles(bad_words, 1)
        with pytest.raises(ValueError, match="words and ports must be positive"):
            march_c_minus_cycles(bad_words, 1)
        with pytest.raises(ValueError, match="words and ports must be positive"):
            march_ss_cycles(bad_words, 1)
        with pytest.raises(ValueError, match="words must be positive"):
            logical_operations("MATS+", bad_words)

    for bad_ports in (0, -1, -2):
        with pytest.raises(ValueError, match="words and ports must be positive"):
            mats_plus_cycles(1, bad_ports)
        with pytest.raises(ValueError, match="words and ports must be positive"):
            march_c_minus_cycles(1, bad_ports)
        with pytest.raises(ValueError, match="words and ports must be positive"):
            march_ss_cycles(1, bad_ports)

    for bad_clock in (0, -1, -800, -0.5):
        with pytest.raises(ValueError, match="test_clock_mhz must be positive"):
            mats_plus_time_us(1, 1, bad_clock)
        with pytest.raises(ValueError, match="test_clock_mhz must be positive"):
            march_c_minus_time_us(1, 1, bad_clock)
        with pytest.raises(ValueError, match="test_clock_mhz must be positive"):
            march_ss_time_us(1, 1, bad_clock)


def test_march_ss_formula_across_words_ports_and_clocks():
    assert "width" not in inspect.signature(march_ss_cycles).parameters
    assert march_ss_cycles(32, 1) == 22 * 32 * 2 * 1
    assert march_ss_cycles(512, 1) == 22528
    assert march_ss_cycles(512, 2) == 45056
    assert march_ss_cycles(8192, 1) == 22 * 8192 * 2
    assert march_ss_time_us(512, 1, 800) == 28.16
    assert march_ss_time_us(512, 1, 1600) == 14.08
    assert march_ss_time_us(512, 2, 800) == 56.32
    assert march_ss_time_us(32, 2, 1600) == 1.76
    assert march_ss_time_us(32, 2, 2000) == 1.41
    assert march_ss_time_us(1024, 1, 800) == 56.32


def test_doubling_the_clock_halves_march_ss_time():
    slow = march_ss_time_us(512, 1, 800)
    fast = march_ss_time_us(512, 1, 1600)
    assert march_ss_cycles(512, 1) == 22528
    assert fast * 2 == slow
    assert march_ss_time_us(32, 2, 3200) * 2 == march_ss_time_us(32, 2, 1600)


def test_width_is_not_part_of_the_formula(memories: pd.DataFrame):
    same_shape = memories.groupby(["words", "ports", "test_clock_mhz"]).filter(
        lambda group: group["width_bits"].nunique() > 1
    )
    assert len(same_shape) > 0
    assert width_changes_cycle_count(memories) is False
    pair = same_shape.groupby(["words", "ports", "test_clock_mhz"]).head(2)
    first = pair.iloc[0]
    calculated = march_ss_cycles(int(first["words"]), int(first["ports"]))
    assert calculated == int(first["march_ss_cycles"])
    assert int(first["width_bits"]) != int(pair.iloc[1]["width_bits"]) or pair["width_bits"].nunique() > 1


def test_all_inventory_rows_match_stored_march_ss_time(memories: pd.DataFrame):
    rows, matched, max_error = inventory_march_ss_agreement(memories)
    assert rows == 1200
    assert matched == 1200
    assert max_error <= 0.001
    for words, ports, clock in ((32, 2, 2000), (512, 1, 1200), (8192, 1, 800)):
        result = evaluate_algorithm("MarchSS", words, ports, clock)
        assert result.logical_operations == 22 * words
        assert result.reads == 13 * words
        assert result.writes == 9 * words
        assert result.cycles == 22 * words * 2 * ports
        assert result.execution_time_us == march_ss_time_us(words, ports, clock)


def test_all_inventory_rows_satisfy_timing_hierarchy(memories: pd.DataFrame):
    assert len(memories) == 1200
    mats_cycles = 5 * memories["words"] * 2 * memories["ports"]
    mats_times = (mats_cycles / memories["test_clock_mhz"]).round(2)

    mc_cycles = 10 * memories["words"] * 2 * memories["ports"]
    mc_times = (mc_cycles / memories["test_clock_mhz"]).round(2)

    mss_cycles = 22 * memories["words"] * 2 * memories["ports"]
    mss_times = (mss_cycles / memories["test_clock_mhz"]).round(2)

    # 100% strict ordering
    assert bool((mats_times < mc_times).all())
    assert bool((mc_times < mss_times).all())
    assert bool((mss_cycles == memories["march_ss_cycles"]).all())
    assert bool(np.isclose(memories["march_ss_time_us"], mss_times, rtol=0, atol=0.001).all())


def test_march_timing_api_exposes_verified_times():
    payload = TestClient(app).get("/api/techniques/march-timing").json()
    by_id = {item["algorithm_id"]: item for item in payload["algorithms"]}
    assert list(by_id) == ["MATS+", "MarchC-", "MarchSS"]
    for algorithm_id, expected_ops in (("MATS+", 5), ("MarchC-", 10), ("MarchSS", 22)):
        item = by_id[algorithm_id]
        assert item["timing_status_label"] == "VERIFIED FOR THIS PROJECT"
        assert item["timing_status"] == "verified_for_this_project"
        assert item["execution_time_available"] is True
        assert item["cycle_equation"] == f"{expected_ops} * words * 2 * ports"
        assert item["execution_time_equation"] == f"({expected_ops} * words * 2 * ports) / test_clock_mhz microseconds, rounded to 0.01"

    assert payload["rows_checked"] == 1200
    assert payload["rows_matched"] == 1200
    assert payload["width_changes_cycle_count"] is False
    for example in payload["examples"]:
        results = {item["algorithm_id"]: item for item in example["algorithms"]}
        words = example["words"]
        ports = example["ports"]
        clock = example["test_clock_mhz"]
        assert results["MATS+"]["execution_time_us"] == mats_plus_time_us(words, ports, clock)
        assert results["MarchC-"]["execution_time_us"] == march_c_minus_time_us(words, ports, clock)
        assert results["MarchSS"]["execution_time_us"] == march_ss_time_us(words, ports, clock)
        assert results["MATS+"]["cycles"] == 5 * words * 2 * ports
        assert results["MarchC-"]["cycles"] == 10 * words * 2 * ports
        assert results["MarchSS"]["cycles"] == 22 * words * 2 * ports
        assert results["MATS+"]["execution_time_us"] < results["MarchC-"]["execution_time_us"] < results["MarchSS"]["execution_time_us"]
