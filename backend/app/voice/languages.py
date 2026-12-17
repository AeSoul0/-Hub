"""
@file backend/app/voice/languages.py
@description The language of each ElevenLabs voice (ADR-034, ADR-081), kept
from the last voice list, so the interface knows the voice language without
a new request. A leaf: the voice engines write it, the interface reads it.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

# ElevenLabs labels name a language in several ways ("it", "italian", ...).
_LABEL_CODES = {
    "en": "en",
    "english": "en",
    "it": "it",
    "italian": "it",
    "italiano": "it",
    "es": "es",
    "spanish": "es",
    "fr": "fr",
    "french": "fr",
    "de": "de",
    "german": "de",
    "pt": "pt",
    "portuguese": "pt",
}

# voice_id -> language code, from the last ElevenLabs voice list.
_elevenlabs_languages: Dict[str, str] = {}


def remember_elevenlabs_languages(voices: Any) -> None:
    """
    Keep the language of each listed ElevenLabs voice (ElevenLabs returns it
    among the labels), so the voice language is known without a new request.
    """
    for voice in voices or []:
        labels = voice.get("labels") if isinstance(voice, dict) else None
        if not isinstance(labels, dict):
            continue
        code = _LABEL_CODES.get(str(labels.get("language") or "").strip().lower())
        if code:
            _elevenlabs_languages[str(voice.get("voice_id") or "")] = code


def elevenlabs_language(voice_id: str) -> Optional[str]:
    """The language of an ElevenLabs voice from the last list, or None."""
    return _elevenlabs_languages.get(voice_id)


__all__ = ["elevenlabs_language", "remember_elevenlabs_languages"]
