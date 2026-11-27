"""Mount a Vite `dist/` folder onto a FastAPI app without shadowing /api routes."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Iterable, Sequence

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


def ensure_packages_path(start: Path | None = None) -> Path | None:
    """Insert repo `packages/` onto sys.path when running an agent in isolation."""
    cur = (start or Path(__file__)).resolve()
    for p in [cur, *cur.parents]:
        packages = p / "packages"
        if (packages / "verilumen_spa").is_dir():
            s = str(packages)
            if s not in sys.path:
                sys.path.insert(0, s)
            return packages
    return None


def mount_spa(
    app: FastAPI,
    dist_dir: Path | str,
    *,
    api_prefixes: Sequence[str] = ("/api", "/docs", "/openapi.json", "/redoc", "/health"),
) -> bool:
    """
    Serve `dist/index.html` + assets. Returns True if mounted.

    Call this **after** API routers are registered. Catch-all skips paths that
    start with any ``api_prefixes`` entry so JSON routes keep working.
    """
    dist = Path(dist_dir)
    index = dist / "index.html"
    if not dist.is_dir() or not index.is_file():
        return False

    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets)), name="spa_assets")

    prefixes: Iterable[str] = tuple(api_prefixes)

    @app.get("/", include_in_schema=False)
    async def spa_root():
        return FileResponse(index)

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        path = "/" + full_path.lstrip("/")
        for prefix in prefixes:
            if path == prefix or path.startswith(prefix.rstrip("/") + "/"):
                raise HTTPException(status_code=404, detail="Not found")
        candidate = dist / full_path
        if candidate.is_file():
            return FileResponse(candidate)
        # SPA client routes (e.g. /three-month)
        return FileResponse(index)

    return True
