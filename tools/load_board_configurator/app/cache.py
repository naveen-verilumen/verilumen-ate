"""
M6.3 - result cache.

Key = SHA-256 of (pin list + rails + card table + config + scenario + site count). The same input returns the
stored result without running the advisor again. Thread-safe, size-limited (oldest entry dropped first).
"""
import hashlib
import json
import threading
from collections import OrderedDict

import pandas as pd


def _frame(df):
    if df is None:
        return None
    d = df.reset_index() if df.index.name else df
    return json.loads(d.to_json(orient="split", date_format="iso"))


def make_key(pins, rails, spec, cfg, scenario, n_sites, extra=None):
    payload = dict(pins=_frame(pins), rails=_frame(rails), spec=_frame(spec), scenario=scenario, n=int(n_sites),
                   cfg={k: (dict(sorted(v.items())) if isinstance(v, dict) else v) for k, v in sorted(cfg.items())},
                   extra=extra)
    raw = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class ResultCache:
    def __init__(self, max_items=64):
        self.max_items, self._d, self._lock = max_items, OrderedDict(), threading.Lock()
        self.hits = self.misses = 0

    def get(self, key):
        with self._lock:
            if key in self._d:
                self._d.move_to_end(key)
                self.hits += 1
                return self._d[key]
            self.misses += 1
            return None

    def put(self, key, value):
        with self._lock:
            self._d[key] = value
            self._d.move_to_end(key)
            while len(self._d) > self.max_items:
                self._d.popitem(last=False)

    def __len__(self):
        return len(self._d)
