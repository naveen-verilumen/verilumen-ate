"""Session-close measurements. This module does not change the action space or the reward."""

from __future__ import annotations

import numpy as np

from app.techniques.scheduling.environment import SchedulingEnv
from app.techniques.scheduling.inventory import Inventory, session_duration, session_power
from app.techniques.scheduling.scenarios import ActiveRules

CLOSE_DEFINITION = (
    "A close is premature when the action mask still allows at least one unscheduled memory to join. "
    "It is necessary when that count is zero. "
    "premature_makespan_share is the sum of premature session durations divided by the schedule makespan. "
    "It is not an estimate of the makespan that would remain if those closes were delayed."
)


def session_close_diagnostics(sessions: list[list[int]], inventory: Inventory, rules: ActiveRules) -> dict:
    """Replay a sequential schedule and record the mask at each close."""
    env = SchedulingEnv(inventory, rules)
    env.reset()
    closes: list[dict] = []
    replay_completed = True
    replay_failure = None
    for session in sessions:
        if not session:
            continue
        for index in session:
            _observation, _reward, _done, info = env.step(int(index))
            if info.get("rejected"):
                replay_completed = False
                replay_failure = "placement_rejected"
                break
        if not replay_completed:
            break
        mask = env.mask()
        legal = int(mask[: inventory.n].sum())
        duration = session_duration(list(env.session), inventory)
        power = session_power(list(env.session), inventory)
        closes.append(
            {
                "session_index": len(closes),
                "premature": legal > 0,
                "necessary": legal == 0,
                "remaining_legal_memories": legal,
                "session_duration_us": round(float(duration), 6),
                "session_power_mw": round(float(power), 6),
                "remaining_memories": int((~env.scheduled).sum()),
                "session_size": len(env.session),
            }
        )
        _observation, _reward, _done, info = env.step(inventory.n)
        if info.get("rejected"):
            replay_completed = False
            replay_failure = "close_rejected"
            break
    durations = [row["session_duration_us"] for row in closes]
    makespan = float(sum(durations))
    premature_duration = float(sum(row["session_duration_us"] for row in closes if row["premature"]))
    return {
        "definition": CLOSE_DEFINITION,
        "replay_completed": replay_completed,
        "replay_failure": replay_failure,
        "close_count": len(closes),
        "premature_close_count": sum(1 for row in closes if row["premature"]),
        "necessary_close_count": sum(1 for row in closes if row["necessary"]),
        "premature_makespan_share": None if makespan <= 0 else round(premature_duration / makespan, 6),
        "session_duration_us": _spread(durations),
        "closes": closes,
    }


def _spread(values: list[float]) -> dict:
    array = np.asarray(values, dtype=np.float64)
    return {
        "count": int(array.size),
        "mean": None if array.size == 0 else round(float(array.mean()), 6),
        "std": None if array.size < 2 else round(float(array.std(ddof=1)), 6),
        "std_ddof": 1,
        "min": None if array.size == 0 else round(float(array.min()), 6),
        "median": None if array.size == 0 else round(float(np.median(array)), 6),
        "max": None if array.size == 0 else round(float(array.max()), 6),
    }
