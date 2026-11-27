"""Fixed-capacity experience replay. Oldest transitions are overwritten."""

from __future__ import annotations

import numpy as np


class ReplayBuffer:
    """Stores encoded states. It does not store labels or the episode object."""

    def __init__(self, capacity: int, pattern_count: int, feature_count: int) -> None:
        if capacity < 1 or pattern_count < 1 or feature_count < 1:
            raise ValueError("replay capacity and state shape must be positive")
        self.capacity = int(capacity)
        self.pattern_count = int(pattern_count)
        self.feature_count = int(feature_count)
        shape = (self.capacity, self.pattern_count, self.feature_count)
        self.states = np.zeros(shape, dtype=np.float64)
        self.next_states = np.zeros(shape, dtype=np.float64)
        self.actions = np.zeros(self.capacity, dtype=np.int64)
        self.rewards = np.zeros(self.capacity, dtype=np.float64)
        self.dones = np.zeros(self.capacity, dtype=np.bool_)
        self.next_legal = np.zeros((self.capacity, self.pattern_count), dtype=np.bool_)
        self.position = 0
        self.size = 0

    def add(
        self,
        state: np.ndarray,
        action_slot: int,
        reward: float,
        next_state: np.ndarray,
        next_legal: np.ndarray,
        done: bool,
    ) -> None:
        state = np.asarray(state, dtype=np.float64)
        nxt = np.asarray(next_state, dtype=np.float64)
        legal = np.asarray(next_legal, dtype=bool)
        expected = (self.pattern_count, self.feature_count)
        if state.shape != expected or nxt.shape != expected or legal.shape != (self.pattern_count,):
            raise ValueError("transition shape does not match this buffer")
        if not 0 <= int(action_slot) < self.pattern_count:
            raise ValueError("action slot is outside the pattern axis")
        if not np.isfinite(state).all() or not np.isfinite(nxt).all() or not np.isfinite(reward):
            raise ValueError("transition contains a non-finite value")
        index = self.position
        self.states[index] = state
        self.next_states[index] = nxt
        self.actions[index] = int(action_slot)
        self.rewards[index] = float(reward)
        self.dones[index] = bool(done)
        self.next_legal[index] = legal
        self.position = (self.position + 1) % self.capacity
        self.size = min(self.size + 1, self.capacity)

    def sample(self, batch_size: int, rng: np.random.Generator) -> dict[str, np.ndarray]:
        if batch_size < 1:
            raise ValueError("batch size must be positive")
        if self.size < batch_size:
            raise ValueError("replay does not yet hold a full batch")
        index = rng.choice(self.size, size=batch_size, replace=False)
        return {
            "states": self.states[index],
            "actions": self.actions[index],
            "rewards": self.rewards[index],
            "next_states": self.next_states[index],
            "dones": self.dones[index],
            "next_legal": self.next_legal[index],
        }
