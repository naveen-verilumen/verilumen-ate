"""Value-based DQN. Greedy ties break toward the smaller pattern id."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from rl.environment import PolicyObservation
from rl_dqn.network import Adam, QNetwork, clip_grads, loss_and_grad_scale
from rl_dqn.replay_buffer import ReplayBuffer
from rl_dqn.state import STATE_FEATURES, StateNorm, encode_state, fit_state_norm


@dataclass(frozen=True)
class DQNConfig:
    """Primary training settings. Sensitivity may change the step cost only at the caller."""

    seed: int = 42
    gamma: float = 0.99
    learning_rate: float = 1e-3
    batch_size: int = 32
    replay_capacity: int = 4096
    hidden: int = 32
    epsilon_start: float = 1.0
    epsilon_end: float = 0.05
    epsilon_decay_steps: int = 2000
    target_update_interval: int = 50
    gradient_clip: float = 5.0
    episodes_per_die: int = 1

    def __post_init__(self) -> None:
        if not 0.0 <= self.gamma < 1.0:
            raise ValueError("gamma must lie in [0, 1)")
        if self.epsilon_start < self.epsilon_end or self.epsilon_end < 0.0 or self.epsilon_start > 1.0:
            raise ValueError("epsilon must decay inside [0, 1]")
        if self.target_update_interval < 1 or self.episodes_per_die < 1:
            raise ValueError("target interval and episode count must be positive")


def bellman_targets(
    rewards: np.ndarray,
    dones: np.ndarray,
    gamma: float,
    next_q: np.ndarray,
    next_legal: np.ndarray,
) -> np.ndarray:
    """r + gamma * max legal Q(s', ·) , or r when the episode is finished."""
    reward = np.asarray(rewards, dtype=np.float64)
    done = np.asarray(dones, dtype=bool)
    q_next = np.asarray(next_q, dtype=np.float64)
    legal = np.asarray(next_legal, dtype=bool)
    if reward.shape != done.shape or q_next.shape != legal.shape or reward.shape[0] != q_next.shape[0]:
        raise ValueError("Bellman inputs must share one batch axis")
    if not np.isfinite(q_next).all() or not np.isfinite(reward).all():
        raise FloatingPointError("Bellman inputs are not finite")
    masked = np.where(legal, q_next, -np.inf)
    maximum = np.max(masked, axis=1)
    missing = ~np.isfinite(maximum)
    if np.any(missing & ~done):
        raise ValueError("a non-terminal transition has no legal next action")
    maximum = np.where(missing, 0.0, maximum)
    bootstrap = (~done).astype(np.float64)
    return reward + float(gamma) * maximum * bootstrap


def greedy_action(q_values: np.ndarray, legal_pattern_ids: tuple[int, ...] | list[int]) -> int:
    """Highest Q. Equal values select the smaller pattern id."""
    legal = np.asarray(list(legal_pattern_ids), dtype=int)
    if legal.size < 1:
        raise ValueError("at least one legal pattern is required")
    values = np.asarray(q_values, dtype=np.float64)
    if np.any(legal < 1) or np.any(legal > values.shape[0]):
        raise ValueError("legal pattern id is outside the Q vector")
    chosen = values[legal - 1]
    if not np.isfinite(chosen).all():
        raise FloatingPointError("Q values for legal actions are not finite")
    order = np.lexsort((legal, -chosen))
    return int(legal[order[0]])


class DQNAgent:
    """Online network, target network, and replay. ``act`` reads an observation only."""

    def __init__(self, config: DQNConfig) -> None:
        self.config = config
        self.online = QNetwork(config.hidden, seed=config.seed)
        self.target = self.online.clone()
        self.optimizer = Adam(self.online, config.learning_rate)
        self.norm: StateNorm | None = None
        self.buffer: ReplayBuffer | None = None
        self.learn_steps = 0
        self.env_steps = 0
        self.frozen = False
        self.last_loss: float | None = None
        self.last_grad_norm: float | None = None

    def fit_norm(self, observations: list[PolicyObservation]) -> None:
        if self.frozen or self.learn_steps:
            raise RuntimeError("state normalization is fit before training and is not updated")
        self.norm = fit_state_norm(observations)

    def epsilon(self) -> float:
        if self.frozen:
            return 0.0
        span = max(1, self.config.epsilon_decay_steps)
        fraction = min(1.0, self.env_steps / span)
        start = self.config.epsilon_start
        end = self.config.epsilon_end
        return start + fraction * (end - start)

    def encode(self, observation: PolicyObservation) -> np.ndarray:
        if self.norm is None:
            raise RuntimeError("fit the state norm before encoding")
        return encode_state(observation, self.norm)

    def q_values(self, observation: PolicyObservation, *, target: bool = False) -> np.ndarray:
        network = self.target if target else self.online
        values, _cache = network.forward(self.encode(observation))
        return values

    def act(
        self,
        observation: PolicyObservation,
        legal_pattern_ids: tuple[int, ...],
        rng: np.random.Generator,
        epsilon: float | None = None,
    ) -> int:
        if not isinstance(observation, PolicyObservation):
            raise TypeError("DQN act accepts a PolicyObservation, not an episode or a label vector")
        explore = self.epsilon() if epsilon is None or self.frozen else float(epsilon)
        if self.frozen:
            explore = 0.0
        if explore < 0.0 or explore > 1.0:
            raise ValueError("epsilon must lie in [0, 1]")
        legal = tuple(int(pattern_id) for pattern_id in legal_pattern_ids)
        executed = {index + 1 for index, bit in enumerate(observation.executed_mask) if bit == 1}
        if any(pattern_id in executed for pattern_id in legal):
            raise ValueError("legal actions include an executed pattern")
        if not legal:
            raise ValueError("at least one legal pattern is required")
        if explore > 0.0 and float(rng.random()) < explore:
            return int(rng.choice(np.asarray(legal, dtype=int)))
        return greedy_action(self.q_values(observation), legal)

    def remember(
        self,
        before: PolicyObservation,
        action: int,
        reward: float,
        after: PolicyObservation,
        done: bool,
    ) -> None:
        if self.frozen:
            raise RuntimeError("a frozen DQN does not store holdout transitions")
        if not isinstance(before, PolicyObservation) or not isinstance(after, PolicyObservation):
            raise TypeError("replay stores encoded observations only")
        state = self.encode(before)
        nxt = self.encode(after)
        if self.buffer is None:
            self.buffer = ReplayBuffer(self.config.replay_capacity, state.shape[0], state.shape[1])
        legal = np.asarray([bit == 0 for bit in after.executed_mask], dtype=bool)
        self.buffer.add(state, int(action) - 1, reward, nxt, legal, done)
        self.env_steps += 1

    def learn(self, rng: np.random.Generator) -> float | None:
        if self.frozen:
            raise RuntimeError("a frozen DQN does not learn from holdout rewards")
        if self.buffer is None or self.buffer.size < self.config.batch_size:
            return None
        batch = self.buffer.sample(self.config.batch_size, rng)
        next_q, _next_cache = self.target.forward(batch["next_states"])
        targets = bellman_targets(
            batch["rewards"],
            batch["dones"],
            self.config.gamma,
            next_q,
            batch["next_legal"],
        )
        predictions, cache = self.online.forward(batch["states"])
        chosen = predictions[np.arange(predictions.shape[0]), batch["actions"]]
        loss, scale = loss_and_grad_scale(chosen, targets)
        grads = self.online.action_grads(cache, batch["actions"], scale)
        self.last_grad_norm = clip_grads(grads, self.config.gradient_clip)
        self.optimizer.step(self.online, grads)
        self.learn_steps += 1
        self.last_loss = loss
        if self.learn_steps % self.config.target_update_interval == 0:
            self.target.copy_from(self.online)
        return loss

    def freeze(self) -> None:
        self.frozen = True
        self.target.copy_from(self.online)

    def save(self, path: str) -> None:
        if self.norm is None:
            raise RuntimeError("nothing to save before the state norm is fit")
        np.savez(
            path,
            w1=self.online.w1,
            b1=self.online.b1,
            w2=self.online.w2,
            b2=np.asarray(self.online.b2),
            norm_mean=self.norm.mean,
            norm_std=self.norm.std,
            learn_steps=np.asarray(self.learn_steps),
            env_steps=np.asarray(self.env_steps),
            hidden=np.asarray(self.config.hidden),
            seed=np.asarray(self.config.seed),
            gamma=np.asarray(self.config.gamma),
            feature_names=np.asarray(STATE_FEATURES),
        )

    def load(self, path: str) -> None:
        if self.learn_steps:
            raise RuntimeError("load replaces an untrained agent, not a partially trained one")
        blob = np.load(path, allow_pickle=False)
        hidden = int(blob["hidden"])
        if hidden != self.config.hidden:
            raise ValueError("checkpoint hidden width does not match this agent")
        self.online.w1 = np.asarray(blob["w1"], dtype=np.float64)
        self.online.b1 = np.asarray(blob["b1"], dtype=np.float64)
        self.online.w2 = np.asarray(blob["w2"], dtype=np.float64)
        self.online.b2 = np.asarray(blob["b2"], dtype=np.float64).reshape(())
        self.target.copy_from(self.online)
        self.norm = StateNorm(mean=blob["norm_mean"], std=blob["norm_std"])
        self.learn_steps = int(blob["learn_steps"])
        self.env_steps = int(blob["env_steps"])
        self.frozen = True
