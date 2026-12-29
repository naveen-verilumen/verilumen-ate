"""Mount the built frontend, using the shared Verilumen helper when available."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

API_PREFIXES = ("/api", "/docs", "/openapi.json", "/redoc", "/health")


def _shared_mount(project_root: Path):
    try:
        return importlib.import_module("verilumen_spa.mount").mount_spa
    except ImportError:
        pass
    for parent in project_root.resolve().parents:
        packages = parent / "packages"
        if (packages / "verilumen_spa" / "mount.py").is_file():
            if str(packages) not in sys.path:
                sys.path.append(str(packages))
            return importlib.import_module("verilumen_spa.mount").mount_spa
    return None


def mount_frontend(app: FastAPI, project_root: Path) -> bool:
    dist = project_root / "frontend" / "dist"
    shared = _shared_mount(project_root)
    if shared is not None:
        return shared(app, dist, api_prefixes=API_PREFIXES)

    index = dist / "index.html"
    if not index.is_file():
        return False
    root = dist.resolve()
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=str(dist / "assets")), name="spa_assets")

    @app.get("/", include_in_schema=False)
    async def spa_root():
        return FileResponse(index)

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        path = "/" + full_path.lstrip("/")
        if any(path == prefix or path.startswith(prefix + "/") for prefix in API_PREFIXES):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (root / full_path).resolve()
        if candidate.is_relative_to(root) and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(index)

    return True
