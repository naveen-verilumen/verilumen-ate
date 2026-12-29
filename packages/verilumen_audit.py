"""Low-cardinality process metrics. Never log bodies, headers, paths or exceptions."""
from collections import Counter
from datetime import datetime, timezone
from functools import wraps
from logging.handlers import RotatingFileHandler
from pathlib import Path
from threading import Lock
import json
import logging
import os
import time

_counts = Counter()
_lock = Lock()
_log = logging.getLogger("verilumen.audit")
_log.propagate = False
_log.setLevel(logging.INFO)
_log.addHandler(logging.StreamHandler())
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


def enable_file():
    if os.getenv("VERILUMEN_ENV") == "test" or len(_log.handlers) > 1:
        return
    # Use the launcher's log directory for source runs. Packaged installs supply their own.
    directory = os.getenv("VERILUMEN_AUDIT_DIR")
    if directory:
        try:
            path = Path(directory)
            path.mkdir(parents=True, exist_ok=True)
            name = "hub" if os.getenv("VERILUMEN_UNIFIED") is not None else "mcp"
            _log.addHandler(RotatingFileHandler(path / (name + "-audit.jsonl"),
                                                maxBytes=2_000_000, backupCount=3, encoding="utf8"))
        except OSError:
            _log.warning("Audit file unavailable")


def emit(channel, operation, outcome, start):
    ms = round(1000*(time.monotonic()-start))
    with _lock:
        _counts[channel, operation, str(outcome)] += 1
    _log.info(json.dumps(dict(at=datetime.now(timezone.utc).isoformat(), channel=channel,
                              operation=operation, outcome=str(outcome), duration_ms=ms)))


def snapshot():
    with _lock:
        return {"counts": [dict(channel=c, operation=n, outcome=o, count=v)
                           for (c,n,o),v in sorted(_counts.items())]}


def audited(fn):
    # Preserve the real signature and resolved type hints for FastMCP registration.
    import inspect
    @wraps(fn)
    async def invoke(*args, **kwargs):
        start = time.monotonic()
        outcome = "error"
        try:
            value = await fn(*args, **kwargs)
            outcome = "error" if (getattr(value, "ok", True) is False or
                       isinstance(value, dict) and (value.get("error") or value.get("ok") is False)) else "ok"
            return value
        finally:
            emit("tool", fn.__name__, outcome, start)
    invoke.__signature__ = inspect.signature(fn, eval_str=True)
    return invoke


enable_file()
