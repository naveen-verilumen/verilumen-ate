"""Live DQN ranking for the review dashboard.

The production recommendation stays Random Forest. This module loads one
saved experimental policy and scores the patterns that have not been executed.
It reads revealed PASS/FAIL results only. It does not read structured labels,
and it does not substitute a stored evaluation order.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ml.phase3_data import feature_columns
from recommendation.rf_live import RandomForestLiveHistory
from rl.environment import PolicyObservation
from rl.evaluate import historical_columns
from rl_dqn.agent import DQNAgent, DQNConfig, greedy_action
from rl_dqn.state import STATE_FEATURES

MODEL_VERSION = "dqn-dashboard-1"
HOLDOUT_DIE_KEY = "DIE_06"
MISSING_POLICY = (
    "DQN recommendations are unavailable. No dashboard policy was saved at "
    "reports/dqn_dashboard_policy/model.npz. The completed 54-fold evaluation "
    "did not save its weights, and those weights are not reconstructed here."
)
SCORE_LABEL = "Q-value (model score, not a probability)"

_CACHE: dict[str, tuple[DQNAgent, dict]] = {}


def policy_directory(root: Path | None = None) -> Path:
    base = root or Path(__file__).resolve().parents[2]
    return base / "reports" / "dqn_dashboard_policy"


def holdout_indices(die_keys: list[str], holdout_die_key: str = HOLDOUT_DIE_KEY) -> tuple[list[int], list[int]]:
    """One catalog die key per lot stays out of training. The rule is the die key, not a metric."""
    if holdout_die_key not in die_keys:
        raise ValueError(f"holdout die key {holdout_die_key} is not in the catalog")
    holdout = [index for index, key in enumerate(die_keys) if key == holdout_die_key]
    train = [index for index in range(len(die_keys)) if index not in set(holdout)]
    if not train:
        raise ValueError("DQN training needs at least one die that is not held out")
    if set(train) & set(holdout):
        raise AssertionError("a held-out die is also in the training split")
    return train, holdout


def observation_from_revealed(
    rf_scores: np.ndarray,
    historical_count: np.ndarray,
    historical_rate: np.ndarray,
    same_lot_count: np.ndarray,
    same_lot_rate: np.ndarray,
    revealed: list[tuple[int, str]],
) -> PolicyObservation:
    """Build the policy observation from static features and outcomes already revealed."""
    scores = np.asarray(rf_scores, dtype=np.float64)
    width = int(scores.shape[0])
    columns = (
        np.asarray(historical_count, dtype=np.float64),
        np.asarray(historical_rate, dtype=np.float64),
        np.asarray(same_lot_count, dtype=np.float64),
        np.asarray(same_lot_rate, dtype=np.float64),
    )
    if scores.ndim != 1 or any(column.shape != (width,) for column in columns):
        raise ValueError("DQN features must have one value per pattern")
    mask = [0] * width
    compare: list[str | None] = [None] * width
    for pattern_id, result in revealed:
        slot = int(pattern_id) - 1
        if result not in {"PASS", "FAIL"} or slot < 0 or slot >= width:
            raise ValueError("a revealed outcome must be PASS or FAIL for a known pattern")
        if mask[slot] == 1:
            raise ValueError("a pattern was revealed more than once")
        mask[slot] = 1
        compare[slot] = result
    fails = [index for index, value in enumerate(compare) if value == "FAIL"]
    if fails:
        mean_rf = float(np.mean(scores[fails]))
        rates = columns[1][fails]
        finite = rates[np.isfinite(rates)]
        mean_rate = float(np.mean(finite)) if finite.size else 0.0
    else:
        mean_rf = 0.0
        mean_rate = 0.0
    remaining = tuple(index + 1 for index, bit in enumerate(mask) if bit == 0)
    return PolicyObservation(
        executed_mask=tuple(mask),
        compare_results=tuple(compare),
        remaining_pattern_ids=remaining,
        rf_scores=tuple(float(value) for value in scores),
        historical_count=tuple(float(value) for value in columns[0]),
        historical_rate=tuple(float(value) for value in columns[1]),
        same_lot_count=tuple(float(value) for value in columns[2]),
        same_lot_rate=tuple(float(value) for value in columns[3]),
        steps_taken=sum(mask),
        compare_fail_count=len(fails),
        mean_rf_score_of_compare_fails=mean_rf,
        mean_historical_rate_of_compare_fails=mean_rate,
    )


def revealed_outcomes(observations: list[dict]) -> list[tuple[int, str]]:
    """PASS/FAIL rows already returned by the session. Other fields are ignored."""
    revealed: list[tuple[int, str]] = []
    for row in observations:
        if not isinstance(row, dict):
            continue
        pattern_id = row.get("pattern_id")
        result = row.get("result")
        if isinstance(pattern_id, bool) or not isinstance(pattern_id, int):
            continue
        if result not in {"PASS", "FAIL"}:
            continue
        revealed.append((int(pattern_id), str(result)))
    return revealed


def observation_from_live_history(
    history: RandomForestLiveHistory,
    observations: list[dict],
) -> PolicyObservation:
    """Static features come from the fitted live history. Labels are not on that object."""
    if not isinstance(history, RandomForestLiveHistory):
        raise TypeError("DQN inference reads a RandomForestLiveHistory")
    features = history.features
    if features is None:
        raise RuntimeError("this session has no feature matrix, so DQN cannot score it")
    names = history.feature_names
    expected = feature_columns(True)
    if names is None or tuple(names) != expected:
        raise RuntimeError("the session feature layout does not match the DQN training features")
    matrix = np.asarray(features, dtype=np.float64)
    columns = historical_columns(matrix)
    return observation_from_revealed(
        history.prior,
        columns["historical_count"],
        columns["historical_rate"],
        columns["same_lot_count"],
        columns["same_lot_rate"],
        revealed_outcomes(observations),
    )


def rank_unexecuted(agent: DQNAgent, observation: PolicyObservation) -> list[dict]:
    """Rank legal patterns by the online network's Q-values. Executed patterns are omitted."""
    if not isinstance(observation, PolicyObservation):
        raise TypeError("DQN ranking accepts a PolicyObservation")
    if not agent.frozen or agent.norm is None:
        raise RuntimeError("DQN ranking requires a frozen policy with a fitted state norm")
    legal = observation.remaining_pattern_ids
    if not legal:
        return []
    values = np.asarray(agent.q_values(observation), dtype=np.float64)
    if values.shape != (observation.pattern_count,):
        raise RuntimeError("Q-value width does not match the pattern count")
    if not np.isfinite(values).all():
        raise FloatingPointError("DQN Q-values are not finite")
    chosen = values[np.asarray(legal, dtype=int) - 1]
    order = np.lexsort((np.asarray(legal, dtype=int), -chosen))
    ranked_ids = [int(legal[int(index)]) for index in order]
    if ranked_ids[0] != greedy_action(values, legal):
        raise RuntimeError("DQN ranking disagrees with greedy action selection")
    executed = {index + 1 for index, bit in enumerate(observation.executed_mask) if bit == 1}
    if set(ranked_ids) & executed or len(ranked_ids) != len(set(ranked_ids)):
        raise RuntimeError("DQN ranking included an executed or repeated pattern")
    rows = []
    for rank, pattern_id in enumerate(ranked_ids, start=1):
        q_value = float(values[pattern_id - 1])
        rows.append(
            {
                "rank": rank,
                "pattern_id": pattern_id,
                "label": f"P{pattern_id}",
                "q_value": q_value,
                "score": q_value,
            }
        )
    return rows


def load_dashboard_agent(directory: Path | None = None) -> tuple[DQNAgent, dict] | None:
    """Load the dashboard policy. A missing file returns None. A bad file raises."""
    folder = directory or policy_directory()
    key = str(folder.resolve()) if folder.exists() else str(folder)
    if directory is None and key in _CACHE:
        return _CACHE[key]
    model_path = folder / "model.npz"
    meta_path = folder / "metadata.json"
    if not model_path.is_file():
        return None
    if not meta_path.is_file():
        raise ValueError("DQN weights exist without metadata, so the policy is not loaded")
    metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    if metadata.get("model_version") != MODEL_VERSION:
        raise ValueError("DQN artifact model version does not match this dashboard")
    if list(metadata.get("state_features") or []) != list(STATE_FEATURES):
        raise ValueError("DQN artifact features do not match the current state")
    blob = np.load(model_path, allow_pickle=False)
    saved_features = [str(name) for name in blob["feature_names"].tolist()]
    if saved_features != list(STATE_FEATURES):
        raise ValueError("saved DQN feature names do not match the current state")
    hidden = int(metadata["hidden"])
    if int(blob["hidden"]) != hidden:
        raise ValueError("DQN metadata hidden width does not match the weight file")
    agent = DQNAgent(
        DQNConfig(
            seed=int(metadata["seed"]),
            hidden=hidden,
            gamma=float(metadata["gamma"]),
        )
    )
    agent.load(str(model_path))
    if not agent.frozen:
        raise RuntimeError("a loaded DQN policy must be frozen")
    loaded = (agent, metadata)
    if directory is None:
        _CACHE[key] = loaded
    return loaded


def dqn_unavailable(message: str, *, artifact_status: str = "unavailable") -> dict:
    return {
        "implementation": "dqn",
        "status": "unavailable",
        "message": message,
        "score_available": False,
        "score_label": SCORE_LABEL,
        "model_version": None,
        "artifact_status": artifact_status,
        "patterns": [],
        "comparison": None,
    }


def top10_comparison(rf_ids: list[int], dqn_ids: list[int]) -> dict[str, list[int]]:
    """First ten remaining Random Forest ids compared with the first ten DQN ids."""
    rf_top = rf_ids[:10]
    dqn_top = dqn_ids[:10]
    rf_set = set(rf_top)
    dqn_set = set(dqn_top)
    return {
        "both": [pattern_id for pattern_id in rf_top if pattern_id in dqn_set],
        "rf_only": [pattern_id for pattern_id in rf_top if pattern_id not in dqn_set],
        "rl_only": [pattern_id for pattern_id in dqn_top if pattern_id not in rf_set],
    }


def latest_outcome(observations: list[dict], pattern_count: int) -> dict | None:
    """Highest-step revealed PASS or FAIL. Other fields are ignored."""
    revealed = []
    for row in observations:
        if not isinstance(row, dict):
            continue
        pattern_id = row.get("pattern_id")
        result = row.get("result")
        if isinstance(pattern_id, bool) or not isinstance(pattern_id, int):
            continue
        if pattern_id < 1 or pattern_id > pattern_count or result not in {"PASS", "FAIL"}:
            continue
        step = row.get("step")
        revealed.append((int(step) if isinstance(step, int) and not isinstance(step, bool) else -1, int(pattern_id), str(result)))
    if not revealed:
        return None
    _step, pattern_id, result = max(revealed, key=lambda item: item[0])
    return {"pattern_id": pattern_id, "label": f"P{pattern_id}", "result": result}


def dqn_payload(
    *,
    session_id: str,
    lot_id: str,
    die_id: str,
    pattern_count: int,
    executed: list[int],
    observations: list[dict],
    dqn: dict,
) -> dict:
    """Session facts plus the DQN ranking. Saved bandit orders are not included."""
    executed_ids = {int(pattern_id) for pattern_id in executed}
    return {
        "session_id": session_id,
        "lot_id": lot_id,
        "die_id": die_id,
        "pattern_count": pattern_count,
        "number_executed": len(executed_ids),
        "number_remaining": pattern_count - len(executed_ids),
        "latest_outcome": latest_outcome(observations, pattern_count),
        "dqn": dqn,
    }


def dqn_section(
    history: RandomForestLiveHistory,
    observations: list[dict],
    rf_pattern_ids: list[int],
    agent: DQNAgent,
    metadata: dict,
) -> dict:
    """Live ranking for one session. Failure is the caller's responsibility to catch."""
    observation = observation_from_live_history(history, observations)
    ranked = rank_unexecuted(agent, observation)
    executed = {index + 1 for index, bit in enumerate(observation.executed_mask) if bit == 1}
    rf_remaining = [int(pattern_id) for pattern_id in rf_pattern_ids if int(pattern_id) not in executed]
    version = str(metadata.get("model_version") or MODEL_VERSION)
    return {
        "implementation": "dqn",
        "status": "ready",
        "message": (
            f"DQN policy {version}. Ranks use the loaded network's Q-values "
            "for patterns that have not been executed. Q-values are model scores, not probabilities. "
            "A revealed PASS or FAIL is written into the DQN state and the ranking is recomputed. "
            "Random Forest still chooses the next pattern. This window does not show that DQN is better."
        ),
        "score_available": True,
        "score_label": SCORE_LABEL,
        "model_version": version,
        "artifact_status": "loaded",
        "patterns": ranked,
        "comparison": top10_comparison(rf_remaining, [int(row["pattern_id"]) for row in ranked]),
    }
