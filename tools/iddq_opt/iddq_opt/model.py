"""Ridge regression: predict the needed settle time from the first 8 samples. Split is by die."""
import numpy as np

from . import config as C
from .settle import CAP, LIMIT_UA, error_after


def features(x):
    d = np.log(np.maximum(x[:7] - x[1:8], 0.02))
    return np.r_[1.0, d, x[0] - x[7] > 100]


def needed(true):
    return next((k for k in range(7, CAP) if error_after(true, k) < LIMIT_UA), CAP)


def train_and_test(keys, measured, true, seed=1):
    rng = np.random.default_rng(seed)
    dies = keys["ECID"].unique()
    test = keys["ECID"].isin(rng.choice(dies, int(0.3 * len(dies)), replace=False)).to_numpy()
    X = np.array([features(x) for x in measured])
    y = np.array([needed(t) for t in true])
    A, b = X[~test], y[~test]
    w = np.linalg.solve(A.T @ A + np.eye(A.shape[1]), A.T @ b)
    margin = np.quantile(b - A @ w, 0.999)  # set on training dies only
    k = np.clip(np.ceil(X[test] @ w + margin), 7, CAP).astype(int)
    err = np.array([error_after(t, i) for t, i in zip(true[test], k)])
    return {"test_curves": int(test.sum()), "pass_share": round(float((err < LIMIT_UA).mean()), 4),
            "mean_settle_ms": round(float(((k + 1) * C.SETTLE_SAMPLE_MS).mean()), 2)}
