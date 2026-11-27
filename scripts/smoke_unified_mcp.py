"""Smoke-test unified hub + MCP endpoints (run after unified_backend is up)."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000"


def _get(path: str, timeout: float = 8.0) -> tuple[int, str]:
    req = urllib.request.Request(BASE + path, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read().decode("utf-8", errors="replace")


def _post(path: str, body: dict, timeout: float = 45.0) -> tuple[int, str]:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        BASE + path,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read().decode("utf-8", errors="replace")


def main() -> int:
    failures = 0

    checks = [
        ("GET", "/health", None),
        ("GET", "/api/unified/status", None),
        ("GET", "/api/mcp/status?refresh=true", None),
        ("POST", "/api/mcp/copilot", {"query": "full suite health audit"}),
        ("POST", "/api/mcp/tools/suite_health", {"refresh": True}),
    ]

    for method, path, body in checks:
        try:
            if method == "GET":
                code, text = _get(path)
            else:
                code, text = _post(path, body or {})
            ok = 200 <= code < 300
            snippet = text.replace("\n", " ")[:160]
            print(f"[{'OK' if ok else 'FAIL'}] {method} {path} -> {code} {snippet}")
            if not ok:
                failures += 1
        except Exception as exc:
            print(f"[FAIL] {method} {path} -> {type(exc).__name__}: {exc}")
            failures += 1

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
