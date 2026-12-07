"""
@file backend/app/core/mounted_secrets.py
@description Read Compose's owner credential from its private mount at startup.
"""

from pathlib import Path


def read_owner_key(path: Path = Path("/run/secrets/aehub_owner_key")) -> dict[str, str]:
    if not path.is_file():
        return {}
    key = path.read_text(encoding="utf-8").strip()
    if not key:
        raise RuntimeError("The mounted ÆHub owner key is empty.")
    return {"AEHUB_SECRET_KEY": key}
