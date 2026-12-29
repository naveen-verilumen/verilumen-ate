"""Sequential session-construction environment. Illegal actions are rejected."""

from __future__ import annotations

from collections import Counter

import numpy as np
import torch

from app.techniques.scheduling.inventory import Inventory, placement_block_reason, session_duration, session_power
from app.techniques.scheduling.scenarios import ActiveRules


class SchedulingEnv:
    def __init__(self, inventory: Inventory, rules: ActiveRules) -> None:
        self.inventory = inventory
        self.rules = rules
        self.reset()

    def reset(self) -> dict:
        self.scheduled = np.zeros(self.inventory.n, dtype=bool)
        self.session: list[int] = []
        self.sessions: list[list[int]] = []
        self.done = False
        self.last_selected: dict | None = None
        self.rejected_actions = 0
        return self.observation()

    def observation(self) -> dict:
        remaining = [self.inventory.mem_id[index] for index in range(self.inventory.n) if not self.scheduled[index]]
        return {
            "current_session": [self.inventory.mem_id[index] for index in self.session],
            "remaining_memories": remaining,
            "selected_memory_features": self.last_selected,
            "current_session_power_mw": session_power(self.session, self.inventory),
            "current_controller_usage": dict(Counter(self.inventory.controller[index] for index in self.session)),
            "configured_zone_power_mw": self._zone_power(),
            "schedule_state": [[self.inventory.mem_id[index] for index in session] for session in self.sessions],
            "done": self.done,
        }

    def mask(self) -> np.ndarray:
        allowed = np.zeros(self.inventory.n + 1, dtype=bool)
        if self.done:
            return allowed
        for index in range(self.inventory.n):
            if self.scheduled[index]:
                continue
            reason = placement_block_reason(
                self.session,
                index,
                self.inventory,
                self.rules.power_cap_mw,
                self.rules.controller_enabled,
                self.rules.zone_limits_mw,
            )
            if reason is None:
                allowed[index] = True
        if self.session:
            allowed[self.inventory.n] = True
        return allowed

    def step(self, action: int) -> tuple[dict, float, bool, dict]:
        if self.done:
            return self.observation(), 0.0, True, {"rejected": True, "reason": "episode_finished"}
        allowed = self.mask()
        if action < 0 or action >= allowed.size or not allowed[action]:
            self.rejected_actions += 1
            return self.observation(), -1.0, False, {"rejected": True, "reason": "masked_or_illegal"}
        if action == self.inventory.n:
            reward = self._close_session()
            if self.scheduled.all() and not self.session:
                self.done = True
                complete = len({index for session in self.sessions for index in session}) == self.inventory.n
                reward += 0.05 if complete else -1.0
            return self.observation(), reward, self.done, {"rejected": False, "action": "close_session"}
        self.session.append(action)
        self.scheduled[action] = True
        self.last_selected = self._features(action)
        return self.observation(), 0.0, False, {"rejected": False, "action": "schedule_memory"}

    def _close_session(self) -> float:
        duration = float(self.inventory.duration_us[self.session].max())
        self.sessions.append(list(self.session))
        self.session = []
        self.last_selected = None
        serial = float(self.inventory.serial_us)
        return -duration / serial if serial else -duration

    def _zone_power(self) -> dict[str, float]:
        totals: dict[str, float] = {}
        for index in self.session:
            zone = self.inventory.zone[index]
            if zone in self.rules.zone_limits_mw or True:
                totals[zone] = totals.get(zone, 0.0) + float(self.inventory.power_mw[index])
        configured = {zone: round(totals.get(zone, 0.0), 3) for zone in self.rules.zone_limits_mw}
        if configured:
            return configured
        return {zone: round(total, 3) for zone, total in sorted(totals.items())}

    def _features(self, index: int) -> dict:
        from app.techniques.scheduling.inventory import NUMERIC_FEATURES

        return {
            "mem_id": self.inventory.mem_id[index],
            **{
                name: float(self.inventory.numeric[index, column])
                for column, name in enumerate(NUMERIC_FEATURES)
            },
            "controller_id": self.inventory.controller[index],
            "irdrop_zone": self.inventory.zone[index],
            "power_domain": self.inventory.domain[index],
        }


def state_tensors(
    embeddings: torch.Tensor,
    scheduled: np.ndarray,
    session: list[int],
    inventory: Inventory,
    rules: ActiveRules,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """Context used by the pointer and critic. Embeddings stay in the autograd graph."""
    spec_dim = embeddings.size(-1)
    if session:
        session_mean = embeddings[session].mean(dim=0)
    else:
        session_mean = torch.zeros(spec_dim, device=embeddings.device, dtype=embeddings.dtype)
    remaining = np.flatnonzero(~scheduled)
    if remaining.size:
        remaining_mean = embeddings[remaining.tolist()].mean(dim=0)
    else:
        remaining_mean = torch.zeros(spec_dim, device=embeddings.device, dtype=embeddings.dtype)
    power = float(inventory.power_mw[session].sum()) if session else 0.0
    cap = rules.power_cap_mw or 0.0
    scalars = torch.tensor(
        [
            power / cap if cap else 0.0,
            len(session) / max(inventory.n, 1),
            1.0 if rules.controller_enabled else 0.0,
            0.0 if rules.power_enforced else 1.0,
        ],
        dtype=embeddings.dtype,
        device=embeddings.device,
    )
    context = torch.cat([session_mean, scalars], dim=0)
    return context, remaining_mean, scalars


def critic_schedule_features(
    scheduled: np.ndarray,
    session: list[int],
    inventory: Inventory,
) -> torch.Tensor:
    """Three critic-only features for the state before the current action.

    Order is fixed: open-session max March SS time / serial March sum,
    remaining memory count / inventory size, unplaced March SS sum / serial March sum.
    On the 1,200-memory inventory the second denominator is 1,200.
    An empty open session contributes zero. A fully scheduled inventory contributes zero remaining workload.
    Closed-session makespan, the current action, and later outcomes are not inputs.
    """
    serial = float(inventory.serial_us)
    duration_scale = serial if np.isfinite(serial) and serial > 0.0 else 0.0
    open_max = float(session_duration(session, inventory))
    remaining = ~np.asarray(scheduled, dtype=bool)
    unplaced = float(inventory.duration_us[remaining].sum()) if remaining.any() else 0.0
    count_scale = inventory.n if inventory.n > 0 else 1
    if duration_scale == 0.0:
        max_fraction = 0.0
        workload_fraction = 0.0
    else:
        max_fraction = open_max / duration_scale
        workload_fraction = unplaced / duration_scale
    return torch.tensor(
        [max_fraction, float(remaining.sum()) / count_scale, workload_fraction],
        dtype=torch.float32,
    )
