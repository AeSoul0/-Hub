"""
@file backend/app/acp/credentials.py
@description Where the ACP bridge finds ÆHub and the key it signs in with
(ADR-098).

- The address: AEHUB_URL; otherwise the file the desktop engine writes when
  it is ready (`desktop-api.json` in its data folder, removed when it stops:
  its port changes at every start); otherwise the Docker install's
  http://127.0.0.1:3002.
- The key: a device key (ADR-089), never the owner's login key, so the
  editor shows up among the devices, its sign-ins are audited and it can be
  revoked on its own. AEHUB_ACP_KEY, or the one `acp.py --login` saved in
  the system keyring under ACP_KEY_NAME.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

DISCOVERY_FILE = "desktop-api.json"
DOCKER_URL = "http://127.0.0.1:3002"
ACP_KEY_NAME = "AEHUB_ACP_DEVICE_KEY"
DEVICE_KEY = re.compile(r"aehub_device_[A-Za-z0-9_-]{43}")
_LOOPBACK_URL = re.compile(r"http://127\.0\.0\.1:\d{1,5}")


def is_device_key(value: str | None) -> bool:
    return bool(value) and DEVICE_KEY.fullmatch(value or "") is not None


def write_discovery(data_dir: Path, port: int) -> Path:
    """Written by the desktop engine once it answers; readable by its user only."""
    path = data_dir / DISCOVERY_FILE
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"url": f"http://127.0.0.1:{port}"}), encoding="utf-8")
    if os.name != "nt":
        temporary.chmod(0o600)
    os.replace(temporary, path)
    return path


def remove_discovery(data_dir: Path) -> None:
    try:
        (data_dir / DISCOVERY_FILE).unlink()
    except FileNotFoundError:
        pass


def discovered_url(data_dir: Path) -> str | None:
    """The desktop engine's address, only if it is a loopback http address."""
    try:
        written = json.loads((data_dir / DISCOVERY_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    url = written.get("url") if isinstance(written, dict) else None
    return url if isinstance(url, str) and _LOOPBACK_URL.fullmatch(url) else None


def api_url(data_dir: Path) -> str:
    configured = os.getenv("AEHUB_URL", "").strip()
    if configured:
        return configured.rstrip("/")
    return discovered_url(data_dir) or DOCKER_URL


__all__ = [
    "ACP_KEY_NAME",
    "DISCOVERY_FILE",
    "DOCKER_URL",
    "api_url",
    "discovered_url",
    "is_device_key",
    "remove_discovery",
    "write_discovery",
]
