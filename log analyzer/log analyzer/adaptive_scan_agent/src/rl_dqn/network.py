"""Small shared-weight Q network.

Each pattern is one row. The same weights score every row, and the action
value is that row's scalar output. Invalid actions are masked by the caller,
not inside the network.
"""

from __future__ import annotations

import numpy as np

from rl_dqn.state import STATE_FEATURES


class QNetwork:
    """One hidden layer, ReLU, then a linear Q value. Weights are float64."""

    def __init__(self, hidden: int, seed: int, in_dim: int = len(STATE_FEATURES)) -> None:
        if hidden < 1 or in_dim < 1:
            raise ValueError("network width must be positive")
        rng = np.random.default_rng(seed)
        self.in_dim = int(in_dim)
        self.hidden = int(hidden)
        self.w1 = rng.normal(0.0, np.sqrt(2.0 / self.in_dim), size=(self.in_dim, self.hidden))
        self.b1 = np.zeros(self.hidden, dtype=np.float64)
        self.w2 = rng.normal(0.0, np.sqrt(2.0 / self.hidden), size=(self.hidden,))
        self.b2 = np.zeros((), dtype=np.float64)
        self._as_float()

    def _as_float(self) -> None:
        self.w1 = np.asarray(self.w1, dtype=np.float64)
        self.b1 = np.asarray(self.b1, dtype=np.float64)
        self.w2 = np.asarray(self.w2, dtype=np.float64)
        self.b2 = np.asarray(self.b2, dtype=np.float64)

    def clone(self) -> QNetwork:
        other = QNetwork(self.hidden, seed=0, in_dim=self.in_dim)
        other.w1 = self.w1.copy()
        other.b1 = self.b1.copy()
        other.w2 = self.w2.copy()
        other.b2 = np.array(self.b2, dtype=np.float64, copy=True)
        return other

    def copy_from(self, other: QNetwork) -> None:
        if other.in_dim != self.in_dim or other.hidden != self.hidden:
            raise ValueError("target network shape does not match")
        self.w1 = other.w1.copy()
        self.b1 = other.b1.copy()
        self.w2 = other.w2.copy()
        self.b2 = np.array(other.b2, dtype=np.float64, copy=True)

    def parameters(self) -> dict[str, np.ndarray]:
        return {"w1": self.w1, "b1": self.b1, "w2": self.w2, "b2": self.b2}

    def forward(self, features: np.ndarray) -> tuple[np.ndarray, dict[str, np.ndarray]]:
        """features is (patterns, in_dim) or (batch, patterns, in_dim)."""
        x = np.asarray(features, dtype=np.float64)
        if x.shape[-1] != self.in_dim or x.ndim not in (2, 3):
            raise ValueError("features must end with the state width")
        z1 = x @ self.w1 + self.b1
        hidden = np.maximum(z1, 0.0)
        q = hidden @ self.w2 + float(self.b2)
        return q, {"x": x, "z1": z1, "h": hidden}

    def action_grads(
        self,
        cache: dict[str, np.ndarray],
        slots: np.ndarray,
        dloss_dq: np.ndarray,
    ) -> dict[str, np.ndarray]:
        """Backpropagate a scalar loss derivative for one chosen action per batch row."""
        x = cache["x"]
        if x.ndim != 3:
            raise ValueError("action gradients expect a batch of states")
        slots = np.asarray(slots, dtype=int)
        grad_q = np.asarray(dloss_dq, dtype=np.float64)
        if slots.shape != grad_q.shape or slots.ndim != 1:
            raise ValueError("one action and one loss derivative per batch row")
        if np.any(slots < 0) or np.any(slots >= x.shape[1]):
            raise ValueError("action slot is outside the pattern axis")
        rows = np.arange(x.shape[0])
        hidden = cache["h"][rows, slots]
        pre = cache["z1"][rows, slots]
        chosen = x[rows, slots]
        relu = (pre > 0.0).astype(np.float64)
        d_hidden = grad_q[:, None] * self.w2[None, :] * relu
        return {
            "w1": chosen.T @ d_hidden,
            "b1": d_hidden.sum(axis=0),
            "w2": hidden.T @ grad_q,
            "b2": np.asarray(grad_q.sum(), dtype=np.float64),
        }


def loss_and_grad_scale(predictions: np.ndarray, targets: np.ndarray) -> tuple[float, np.ndarray]:
    """Mean squared error. The returned scale is d(loss)/d(prediction) per row."""
    pred = np.asarray(predictions, dtype=np.float64)
    target = np.asarray(targets, dtype=np.float64)
    if pred.shape != target.shape or pred.ndim != 1 or pred.size < 1:
        raise ValueError("predictions and targets must be one value per sample")
    error = pred - target
    loss = float(np.mean(error ** 2))
    if not np.isfinite(loss):
        raise FloatingPointError("DQN loss is not finite")
    return loss, (2.0 * error) / float(pred.size)


def clip_grads(grads: dict[str, np.ndarray], max_norm: float) -> float:
    if max_norm <= 0:
        raise ValueError("gradient clip must be positive")
    squares = 0.0
    for value in grads.values():
        squares += float(np.sum(np.asarray(value, dtype=np.float64) ** 2))
    norm = float(np.sqrt(squares))
    if not np.isfinite(norm):
        raise FloatingPointError("DQN gradient is not finite")
    if norm > max_norm:
        scale = max_norm / norm
        for name in grads:
            grads[name] = np.asarray(grads[name], dtype=np.float64) * scale
    return norm


class Adam:
    """Adam on the four Q-network tensors."""

    def __init__(self, network: QNetwork, learning_rate: float) -> None:
        if learning_rate <= 0:
            raise ValueError("learning rate must be positive")
        self.learning_rate = float(learning_rate)
        self.step_count = 0
        self.m = {name: np.zeros_like(value) for name, value in network.parameters().items()}
        self.v = {name: np.zeros_like(value) for name, value in network.parameters().items()}

    def step(self, network: QNetwork, grads: dict[str, np.ndarray]) -> None:
        self.step_count += 1
        beta1 = 0.9
        beta2 = 0.999
        eps = 1e-8
        correction1 = 1.0 - beta1 ** self.step_count
        correction2 = 1.0 - beta2 ** self.step_count
        for name, value in network.parameters().items():
            grad = np.asarray(grads[name], dtype=np.float64)
            if grad.shape != value.shape:
                raise ValueError(f"gradient shape for {name} does not match the parameter")
            self.m[name] = beta1 * self.m[name] + (1.0 - beta1) * grad
            self.v[name] = beta2 * self.v[name] + (1.0 - beta2) * (grad ** 2)
            update = (self.m[name] / correction1) / (np.sqrt(self.v[name] / correction2) + eps)
            if not np.isfinite(update).all():
                raise FloatingPointError("DQN parameter update is not finite")
            updated = value - self.learning_rate * update
            if name == "b2":
                network.b2 = np.asarray(updated, dtype=np.float64)
            else:
                setattr(network, name, updated)
