"""
@file backend/app/instant/language.py
@description Language hints for instant command replies.
"""

from __future__ import annotations

from typing import Sequence

_ITALIAN_HINTS = frozenset(
    {
        "il",
        "lo",
        "la",
        "i",
        "gli",
        "le",
        "l'",
        "un",
        "una",
        "alza",
        "abbassa",
        "aumenta",
        "diminuisci",
        "metti",
        "togli",
        "fai",
        "blocca",
        "schermo",
        "schermata",
        "cattura",
        "canzone",
        "brano",
        "muto",
        "silenzia",
        "audio",
        "suono",
        "musica",
        "piu",
        "forte",
        "piano",
        "pomodoro",
        "pausa",
        "riprendi",
        "successiva",
        "prossima",
        "precedente",
        "salta",
    }
)
_ENGLISH_HINTS = frozenset(
    {
        "the",
        "turn",
        "up",
        "down",
        "louder",
        "quieter",
        "lower",
        "increase",
        "decrease",
        "mute",
        "unmute",
        "silence",
        "pause",
        "resume",
        "next",
        "previous",
        "track",
        "song",
        "skip",
        "lock",
        "screen",
        "screenshot",
        "capture",
        "computer",
        "focus",
        "music",
        "sound",
    }
)


def guess_language(words: Sequence[str]) -> str:
    it_score = sum(1 for word in words if word in _ITALIAN_HINTS)
    en_score = sum(1 for word in words if word in _ENGLISH_HINTS)
    return "en" if en_score > it_score else "it"
