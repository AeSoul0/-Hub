"""
@file backend/app/core/split_secret.py
@description A secret of any length in the key store (ADR-086, ADR-092).

OAuth sign-ins (MCP servers, the ChatGPT plan) keep a JSON document of
tokens. It lives where the keys changed from the Control Plane live: the OS
keyring in the desktop app, the encrypted vault with Docker (ADR-059). With
neither, it stays in this process only, until it ends. Never in a file, or
in the database in clear.

Windows Credential Manager holds at most 2560 bytes (UTF-16: 1280
characters), so a longer value is written in parts: `<name>` holds
`parts:<n>` and `<name>_1` … `<name>_<n>` the text.
"""

from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional

PART_CHARS = 1000
MAX_PARTS = 32

_memory: Dict[str, str] = {}
_lock = threading.Lock()


class SecretTooLong(ValueError):
    """The value does not fit in MAX_PARTS parts."""


def _store() -> Any:
    from app.core.vault import key_store

    return key_store()


def storage_place() -> str:
    """Where secrets are kept: keyring, vault, or memory (lost at the next start)."""
    store = _store()
    if store is None:
        return "memory"
    return "vault" if getattr(store, "name", "") == "vault" else "keyring"


def _remove(store: Any, name: str) -> None:
    if hasattr(store, "delete"):
        store.delete(name)
    else:
        store.set(name, "")


def _count(head: str) -> int:
    return min(int(head.split(":", 1)[1] or 0), MAX_PARTS) if head.startswith("parts:") else 0


def read_secret(name: str) -> Optional[str]:
    """The whole value of `name`, joined from its parts; None when it is not set."""
    store = _store()
    if store is None:
        with _lock:
            return _memory.get(name)
    head = store.get(name)
    if not head:
        return None
    if not str(head).startswith("parts:"):
        return str(head)
    return "".join(store.get(f"{name}_{index}") or "" for index in range(1, _count(str(head)) + 1))


def write_secret(name: str, value: Optional[str]) -> None:
    """Replace `name` with `value` (None removes it), and remove the parts left over."""
    store = _store()
    if store is None:
        with _lock:
            if value is None:
                _memory.pop(name, None)
            else:
                _memory[name] = value
        return

    before = _count(str(store.get(name) or ""))

    if value is None:
        _remove(store, name)
        parts: List[str] = []
    else:
        parts = [value[start : start + PART_CHARS] for start in range(0, len(value), PART_CHARS)]
        if len(parts) > MAX_PARTS:
            raise SecretTooLong(f"{name} is too long to keep.")
        if len(parts) <= 1:
            store.set(name, value)
            parts = []
        else:
            for index, part in enumerate(parts, start=1):
                store.set(f"{name}_{index}", part)
            store.set(name, f"parts:{len(parts)}")

    for index in range(len(parts) + 1, before + 1):
        _remove(store, f"{name}_{index}")


__all__ = [
    "MAX_PARTS",
    "PART_CHARS",
    "SecretTooLong",
    "read_secret",
    "storage_place",
    "write_secret",
]
