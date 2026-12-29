"""Learned settle estimator: ridge regression that predicts the settled current from the early samples.

Trained from the uploaded settle_curves. The label is the mean of the last samples of each full curve,
so measured data needs no failure analysis. Dies are split so that scores come from unseen dies.
"""
import hashlib

import numpy as np
import pandas as pd

from . import compare

LIMIT_UA, REQUIRED, RIDGE = 0.05, 0.999, 0.01
TAIL = 20         # samples averaged for the settled value
READ_MS = 4.0     # span of the 4 readings, which the time model counts separately from settling
MIN_DIES = 100


def _fit(x, y):
    f = x - x[:, -1:]
    d = y - x[:, -1]
    mu, mean = f.mean(0), d.mean()
    z = f - mu
    w = np.linalg.solve(z.T @ z + RIDGE * np.eye(x.shape[1]), z.T @ (d - mean))
    return lambda new: new[:, -1] + mean + (new - new[:, -1:] - mu) @ w


def _cross_errors(x, y, folds=5):
    err = np.empty(len(x))
    for k in range(folds):
        test = np.arange(len(x)) % folds == k
        err[test] = np.abs(_fit(x[~test], y[~test])(x[test]) - y[test])
    return err


def _one_type(wide: pd.DataFrame):
    """Window is chosen on the training dies only; the held-out dies (30%) give the score."""
    held = np.array([int(hashlib.sha256(str(e).encode()).hexdigest(), 16) % 10 < 3 for e in wide.index])
    x, t = wide.to_numpy(float), wide.columns.to_numpy(float)
    y = x[:, -TAIL:].mean(1)
    for n in range(int(np.searchsorted(t, READ_MS)) + 2, len(t) - TAIL + 1):
        if (_cross_errors(x[~held, :n], y[~held]) <= LIMIT_UA).mean() >= REQUIRED:
            err = np.abs(_fit(x[~held, :n], y[~held])(x[held, :n]) - y[held])
            return {"window_ms": float(t[n - 1]), "settle_ms": float(t[n - 1] - READ_MS),
                    "within": int((err <= LIMIT_UA).sum()), "tested": int(held.sum()), "trained": int((~held).sum())}
    return None


def train(curves: pd.DataFrame) -> dict | None:
    """One model per curve type. None when there is too little data or no window reaches the requirement."""
    out = {}
    for name, rc in (("range", True), ("plain", False)):
        g = curves[curves.range_change == rc]
        wide = g.pivot_table(index="ecid", columns="t_ms", values="measured_ua").dropna()
        if len(wide) < MIN_DIES or len(wide.columns) <= TAIL:
            return None
        out[name] = _one_type(wide)
        if out[name] is None:
            return None
    within = sum(out[k]["within"] for k in ("range", "plain"))
    tested = sum(out[k]["tested"] for k in ("range", "plain"))
    return {**out, "within_pct": 100 * within / tested, "curves": tested,
            "accepted": within / tested >= REQUIRED}


def settle_values(curves: pd.DataFrame) -> dict:
    """The model's settle times when it passes on unseen dies, otherwise the fixed rule's."""
    m = train(curves)
    if m is None or not m["accepted"]:
        return compare.settle_values(curves)
    return {"range_ms": m["range"]["settle_ms"], "plain_ms": m["plain"]["settle_ms"],
            "within_pct": m["within_pct"], "curves": m["curves"]}
