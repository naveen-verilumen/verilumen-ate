"""Serve built Vite/React SPAs from FastAPI (unified frontend — no Vite dev servers)."""

from .mount import mount_spa

__all__ = ["mount_spa"]
