"""
@file backend/app/voice/paths.py
@description Where the speech models live: AEHUB_VOICE_MODELS_DIR, by
default ~/.cache/aehub/voice (the desktop app puts it next to the
database). A leaf, so the engines and the Piper catalogue (ADR-111) can
both use it without importing each other.
"""

from __future__ import annotations

import os
from pathlib import Path


def models_dir() -> Path:
    configured = os.getenv("AEHUB_VOICE_MODELS_DIR", "").strip()
    folder = Path(configured) if configured else Path.home() / ".cache" / "aehub" / "voice"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


__all__ = ["models_dir"]
