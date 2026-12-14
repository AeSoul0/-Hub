"""
@file backend/app/desktop/shell.py
@description Requests from the engine to the desktop shell (main.rs), on the engine's stdout.

The window's page has no Tauri IPC (ADR-020): when the page needs the shell,
it asks the engine, and the engine writes one JSON line on its stdout, the
channel the shell already reads for "ready" and "error" (desktop.py).

Only the events in `SHELL_EVENTS` can be sent, and only in the desktop app:
on the Docker setup nothing is written. Today there is one:

- "offer_update": the SYSTEM page found a newer version (Check now); the
  shell runs its own signed check and shows the same dialog as at start.
"""

from __future__ import annotations

import json
import sys
import threading

from app.desktop.launch import desktop_mode

SHELL_EVENTS = frozenset({"offer_update"})

_lock = threading.Lock()


def tell_shell(event: str) -> bool:
    """
    Send `event` to the desktop shell. False when there is no shell (the
    Docker setup) or its channel is closed (the app is closing).
    """
    if event not in SHELL_EVENTS:
        raise ValueError(f"Not an event for the desktop shell: {event!r}")
    if not desktop_mode():
        return False

    out = sys.__stdout__
    if out is None:
        return False
    try:
        with _lock:
            out.write(json.dumps({"event": event}) + "\n")
            out.flush()
    except (OSError, ValueError):
        # A closed pipe: the shell is gone or going.
        return False
    return True


__all__ = ["SHELL_EVENTS", "tell_shell"]
