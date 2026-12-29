"""Settle detection. Error = mean of the 4 x 1 ms readings taken after stopping, on the noise-free curve, minus 40 ms value."""
import numpy as np
import pandas as pd

from . import config as C

LIMIT_UA = 0.050
CAP = int(C.SETTLE_CAP_MS / C.SETTLE_SAMPLE_MS) - 1  # index of the 20 ms sample


def load_curves(path):
    df = pd.read_csv(path).sort_values(["ECID", "range_change", "t_ms"])
    keys = df[["ECID", "range_change"]].iloc[::80].reset_index(drop=True)
    return keys, df["measured_ua"].to_numpy().reshape(-1, 80), df["true_ua"].to_numpy().reshape(-1, 80)


def detect(x, window=1, agree_na=C.SETTLE_AGREE_NA):
    """Index where the mean of the last `window` samples agrees with the mean of the window before."""
    for k in range(2 * window - 1, CAP):
        if abs(x[k - window + 1:k + 1].mean() - x[k - 2 * window + 1:k - window + 1].mean()) <= agree_na / 1000:
            return k
    return CAP


def error_after(true, k):
    return abs(true[k + 2:k + 10:2].mean() - true[-1])


def evaluate(keys, measured, true, window, agree_na):
    stops = np.array([detect(x, window, agree_na) for x in measured])
    err = np.array([error_after(t, k) for t, k in zip(true, stops)])
    ms = (stops + 1) * C.SETTLE_SAMPLE_MS
    rc = keys["range_change"].to_numpy()
    return {"window": window, "agree_na": agree_na, "pass_share": round(float((err < LIMIT_UA).mean()), 4),
            "settle_range_ms": round(float(ms[rc].mean()), 2), "settle_plain_ms": round(float(ms[~rc].mean()), 2),
            "capped": int((stops == CAP).sum())}


def fixed_wait_share(keys, measured, true, window, agree_na, seed=3):
    """Guide check: noisy 4-reading result after detection vs after a 20 ms wait, within 50 nA."""
    rng = np.random.default_rng(seed)
    hits = []
    for x, t in zip(measured, true):
        k = detect(x, window, agree_na)
        noise = rng.normal(0, C.NOISE_1_READING_NA / 1000 / np.sqrt(C.READINGS_PER_VECTOR), 2)
        a = t[k + 2:k + 10:2].mean() + noise[0]
        b = t[CAP + 2:CAP + 10:2].mean() + noise[1]
        hits.append(abs(a - b) < LIMIT_UA)
    return round(float(np.mean(hits)), 4)


def search(keys, measured, true):
    rules = [evaluate(keys, measured, true, w, a) for w in (1, 2, 3, 4, 6) for a in (5, 10, 20, 30)]
    return pd.DataFrame(rules)


def best(table, target=0.999):
    ok = table[table.pass_share >= target]
    if ok.empty:
        return None
    return ok.loc[(ok.settle_range_ms + ok.settle_plain_ms).idxmin()].to_dict()


def t8_estimate(window=2, agree_na=30, tau_ms=0.2, n=600, seed=11):
    """Simulated settle with switched decoupling (time constant 0.2 ms, from the guide)."""
    rng = np.random.default_rng(seed)
    t = np.arange(1, 81) * C.SETTLE_SAMPLE_MS
    out = {}
    for name, typical in (("settle_range_ms", 3.8), ("settle_plain_ms", 1.0)):
        amp = typical * np.exp(rng.normal(0, 0.35, n))
        amp = np.where(rng.random(n) < 0.02, 50000.0, amp)
        true = 4 + amp[:, None] * np.exp(-t / tau_ms)
        noisy = true + rng.normal(0, C.NOISE_1_READING_NA / 1000, true.shape)
        stops = np.array([detect(x, window, agree_na) for x in noisy])
        out[name] = round(float((stops + 1).mean() * C.SETTLE_SAMPLE_MS), 2)
        out[name.replace("_ms", "_pass")] = round(float(np.mean([error_after(x, k) < LIMIT_UA for x, k in zip(true, stops)])), 4)
    return out
