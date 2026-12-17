"""
M6.2 - background jobs for the ~11 s advisor run.

submit() returns a job id at once; the caller (API / UI) polls get(). Status values: queued, running, done, failed.
A cache hit returns a job that is already 'done'. Error text has temp paths removed (no path echo).
"""
import re
import tempfile
import threading
import time
import uuid
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

from app.cache import ResultCache, make_key
from app.advisor.runner import run_advisor

MAX_JOBS = 200


def _clean_error(e):
    msg = f"{type(e).__name__}: {e}"
    msg = msg.replace(tempfile.gettempdir(), "<tmp>")
    return re.sub(r"(/[\w.\-]+){2,}", "<path>", msg)[:300]


class JobManager:
    def __init__(self, workers=2, cache=None, runner=run_advisor):
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="lbc-advisor")
        self._jobs, self._lock = OrderedDict(), threading.Lock()
        self.cache = cache if cache is not None else ResultCache()
        self._runner = runner

    # -- internals
    def _new(self, status="queued", result=None, cached=False):
        jid = uuid.uuid4().hex[:12]
        job = dict(id=jid, status=status, result=result, error=None, cached=cached, created=time.time(), started=None, finished=None)
        with self._lock:
            self._jobs[jid] = job
            while len(self._jobs) > MAX_JOBS:
                self._jobs.popitem(last=False)
        return jid, job

    def _work(self, job, key, kwargs):
        job["status"], job["started"] = "running", time.time()
        try:
            res = self._runner(**kwargs)
            self.cache.put(key, res)
            job["result"], job["status"] = res, "done"
        except Exception as e:                      # keep the service alive; report a clean message
            job["error"], job["status"] = _clean_error(e), "failed"
        finally:
            job["finished"] = time.time()

    # -- public
    def submit_advisor(self, pins, rails, spec, system, plan, board_xlsx, past_xlsx, cfg, scenario="B"):
        key = make_key(pins, rails, spec, cfg, scenario, plan["n"])
        hit = self.cache.get(key)
        if hit is not None:
            jid, job = self._new("done", hit, cached=True)
            job["started"] = job["finished"] = time.time()
            return jid
        jid, job = self._new()
        kwargs = dict(pins=pins, rails=rails, spec=spec, system=system, plan=plan, board_xlsx=board_xlsx,
                      past_xlsx=past_xlsx, scenario=scenario)
        self._pool.submit(self._work, job, key, kwargs)
        return jid

    def get(self, jid):
        job = self._jobs.get(jid)
        if job is None:
            return None
        return {k: job[k] for k in ("id", "status", "result", "error", "cached")}

    def wait(self, jid, timeout=120):
        end = time.time() + timeout
        while time.time() < end:
            j = self.get(jid)
            if j and j["status"] in ("done", "failed"):
                return j
            time.sleep(0.05)
        return self.get(jid)

    def shutdown(self):
        self._pool.shutdown(wait=False)
