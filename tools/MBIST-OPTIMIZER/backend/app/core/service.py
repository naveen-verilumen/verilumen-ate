"""Service-level settings for standalone and Verilumen suite operation."""

from __future__ import annotations

import ipaddress
import os
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from urllib.parse import urlsplit

AGENT_ID = "mbist_optimizer"
HOST = "127.0.0.1"
STANDALONE_API_PORT = 8088
STANDALONE_VITE_PORT = 5188
SUITE_API_PORT = 8012
HUB_PORT = 3000
CSP = "frame-ancestors 'self' http://127.0.0.1:3000 http://localhost:3000"

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}
_DEFAULT_PORTS = {"http": 80, "https": 443}
_HOST_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


def _flag(env: Mapping[str, str], name: str) -> bool | None:
    raw = env.get(name, "").strip().lower()
    if not raw:
        return None
    if raw in _TRUE:
        return True
    if raw in _FALSE:
        return False
    raise ValueError(f"{name} must be a boolean value such as 1 or 0.")


def _port(env: Mapping[str, str], name: str) -> int | None:
    raw = env.get(name, "").strip()
    if not raw:
        return None
    if not raw.isdigit() or not 1024 <= int(raw) <= 65535:
        raise ValueError(f"{name} must be an integer port between 1024 and 65535.")
    return int(raw)


def _validate_hostname(hostname: str) -> str:
    if not hostname:
        raise ValueError("Missing hostname")
    try:
        return str(ipaddress.ip_address(hostname))
    except ValueError:
        pass
    if len(hostname) > 253 or hostname.startswith(".") or hostname.endswith(".") or ".." in hostname:
        raise ValueError(f"Invalid hostname: {hostname!r}")
    labels = hostname.split(".")
    if not all(_HOST_LABEL_RE.match(label) for label in labels):
        raise ValueError(f"Invalid hostname: {hostname!r}")
    if len(labels) > 1 and labels[-1].isdigit():
        raise ValueError(f"Invalid hostname: {hostname!r}")
    return hostname


def _extract_raw_port(netloc: str) -> str | None:
    if netloc.startswith("["):
        closing = netloc.find("]")
        if closing == -1:
            raise ValueError(f"Malformed IPv6 netloc: {netloc!r}")
        remainder = netloc[closing + 1 :]
        if not remainder:
            return None
        if not remainder.startswith(":"):
            raise ValueError(f"Malformed IPv6 port suffix: {netloc!r}")
        return remainder[1:]
    if netloc.count(":") > 1:
        raise ValueError(f"Malformed netloc: {netloc!r}")
    if ":" not in netloc:
        return None
    _, raw_port = netloc.split(":", 1)
    return raw_port


def normalize_cors_origin(value: str) -> str:
    """Parse, strictly validate, and canonicalize an HTTP/HTTPS origin using urlsplit."""
    candidate = value.strip()
    if (
        not candidate
        or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in candidate)
        or any(bad in candidate for bad in ("*", "?", "#", "\\", ";"))
    ):
        raise ValueError(f"VERILUMEN_CORS_ORIGINS contains an invalid origin: {value!r}")

    parsed = urlsplit(candidate)
    scheme = parsed.scheme.lower()
    if scheme not in _DEFAULT_PORTS:
        raise ValueError(f"VERILUMEN_CORS_ORIGINS contains an invalid scheme: {value!r}")
    if (
        parsed.username is not None
        or parsed.password is not None
        or "@" in parsed.netloc
        or parsed.path != ""
        or parsed.query != ""
        or parsed.fragment != ""
        or not parsed.netloc
        or not parsed.hostname
    ):
        raise ValueError(f"VERILUMEN_CORS_ORIGINS contains an invalid origin: {value!r}")

    raw_port = _extract_raw_port(parsed.netloc)
    port: int | None = None
    if raw_port is not None:
        if not raw_port.isascii() or not raw_port.isdigit():
            raise ValueError(f"VERILUMEN_CORS_ORIGINS contains a malformed port: {value!r}")
        port = int(raw_port)
        if not 1 <= port <= 65535:
            raise ValueError(f"VERILUMEN_CORS_ORIGINS contains an out-of-range port: {value!r}")

    hostname = _validate_hostname(parsed.hostname.lower())
    host_authority = f"[{hostname}]" if ":" in hostname else hostname
    if port is None or port == _DEFAULT_PORTS[scheme]:
        return f"{scheme}://{host_authority}"
    return f"{scheme}://{host_authority}:{port}"


def is_allowed_cors_origin(origin: str, allowed_origins: Iterable[str]) -> bool:
    """Check whether a candidate Origin matches an allowlist by strict parsed origin equality."""
    try:
        candidate = normalize_cors_origin(origin)
    except ValueError:
        return False
    for allowed in allowed_origins:
        try:
            if candidate == normalize_cors_origin(allowed):
                return True
        except ValueError:
            continue
    return False


def _extra_origin(value: str) -> str:
    try:
        return normalize_cors_origin(value)
    except ValueError as exc:
        raise ValueError(f"VERILUMEN_CORS_ORIGINS contains an invalid origin: {value!r}") from exc


def _loopback_origins(port: int) -> list[str]:
    return [f"http://127.0.0.1:{port}", f"http://localhost:{port}"]


@dataclass(frozen=True)
class ServiceConfig:
    suite_mode: bool
    port: int | None
    vite_port: int | None
    cors_origins: tuple[str, ...]

    def launch_port(self) -> int:
        if self.port is None:
            raise RuntimeError(
                "MBIST_PORT must be set in suite mode to the port assigned in docs/sdlc/port-registry.md."
            )
        return self.port


def load_service_config(env: Mapping[str, str] | None = None) -> ServiceConfig:
    env = os.environ if env is None else env
    suite_mode = _flag(env, "MBIST_SUITE_MODE")
    if suite_mode is None:
        suite_mode = any(
            env.get(name, "").strip().lower() in _TRUE for name in ("VERILUMEN_UNIFIED", "VERILUMEN_PACKAGED")
        )

    port = _port(env, "MBIST_PORT")
    vite_port = _port(env, "MBIST_VITE_PORT")
    if suite_mode:
        port = port or SUITE_API_PORT
    else:
        port = port or STANDALONE_API_PORT
        vite_port = vite_port or STANDALONE_VITE_PORT

    origins: list[str] = []
    for allowed in (HUB_PORT, port, vite_port):
        if allowed is not None:
            origins.extend(_loopback_origins(allowed))
    origins.extend(
        _extra_origin(item.strip()) for item in env.get("VERILUMEN_CORS_ORIGINS", "").split(",") if item.strip()
    )
    return ServiceConfig(
        suite_mode=suite_mode,
        port=port,
        vite_port=vite_port,
        cors_origins=tuple(dict.fromkeys(origins)),
    )
