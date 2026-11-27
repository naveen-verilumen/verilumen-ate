"""
DEPRECATED shim — use `unified_backend.py`.

This file remains so older docs/commands that import `unified_backend_draft:app`
still work. Prefer:

  uvicorn unified_backend:app --host 127.0.0.1 --port 8000
  # or: python run_suite.py   (VERILUMEN_UNIFIED=1 by default)
"""

from unified_backend import app  # noqa: F401

__all__ = ["app"]
