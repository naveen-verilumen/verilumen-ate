"""M9 in-memory run store and advisor job runner (bounded, thread based, no files kept).
Named runs.py so it does not collide with M6's app/jobs.py and app/cache.py."""
import re, secrets, threading, time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

from app import config

_PATH = re.compile(r"([A-Za-z]:\\[^\s'\"]+|/[^\s'\":]+(?:/[^\s'\":]+)+)")


def clean_error(e):
    """Exception text with file paths removed."""
    return f"{type(e).__name__}: {_PATH.sub('<path>', str(e))}"[:300]


class Bounded(OrderedDict):
    def __init__(self, cap):
        super().__init__(); self.cap = cap

    def put(self, k, v):
        self[k] = v; self.move_to_end(k)
        while len(self) > self.cap:
            self.popitem(last=False)


class Jobs:
    def __init__(self):
        self._pool = ThreadPoolExecutor(max_workers=config.ADVISOR_WORKERS)
        self._jobs = Bounded(config.MAX_JOBS_KEPT)
        self._cache = Bounded(config.MAX_JOBS_KEPT)
        self._lock = threading.Lock()

    def submit(self, key, fn):
        """Return a job id at once. Same key as an earlier successful job -> already 'done'."""
        jid = secrets.token_hex(8)
        with self._lock:
            if key in self._cache:
                self._jobs.put(jid, dict(status="done", result=self._cache[key], error=None, cached=True, created=time.time()))
                return jid
            self._jobs.put(jid, dict(status="queued", result=None, error=None, cached=False, created=time.time()))

        def work():
            with self._lock:
                if jid in self._jobs: self._jobs[jid]["status"] = "running"
            try:
                res = fn()
                with self._lock:
                    self._cache.put(key, res)
                    if jid in self._jobs: self._jobs[jid].update(status="done", result=res)
            except Exception as e:                                   # noqa: BLE001 - reported, never raised
                with self._lock:
                    if jid in self._jobs: self._jobs[jid].update(status="failed", error=clean_error(e))
        self._pool.submit(work)
        return jid

    def get(self, jid):
        with self._lock:
            j = self._jobs.get(jid)
            return dict(j) if j else None


JOBS = Jobs()
RUNS = Bounded(config.MAX_RUNS_KEPT)        # run_id -> dict(res, ...)
UPLOADS = Bounded(config.MAX_RUNS_KEPT)     # pinlist_id -> dict(pins, rails)
ENGINE_CACHE = Bounded(config.MAX_RUNS_KEPT)  # analysis key -> run dict
