"""
@file backend/app/commands/lexicon.py
@description Recognizes a natural variation of a computer control by its words.

"alza un po' il volume", "togli il suono", "fai una cattura dello schermo"
are not fixed sentences, but each says one control plainly. A short sentence
is that control when every cue group of its action (app.commands.registry)
has a word in it and each other word is filler (articles, "un po'", "metti",
"please"). Exactly one action must fit: "cambia il volume" (up or down?)
fits none, "alza il volume e apri Spotify" has words that are not filler,
and both go to the engine. Questions never run.

It replaces the embeddings this used to need: the same sentences, no model
to load, and the reason for each answer can be read in the registry.
"""

from __future__ import annotations

from typing import FrozenSet, Optional, Sequence, Tuple

from app.commands.registry import ACTIONS

MAX_WORDS = 8

QUESTION_STARTS = frozenset(
    "che come perche cosa cos quando dove chi qual quale quali quanto quanti spiegami dimmi sai "
    "how why what when where who which explain tell".split()
)

_FILLER_IT = frozenset(
    "il lo la i gli le l' un uno una un' del dello della dei degli delle di al allo alla a da in nel nella sul "
    "sulla mio mia questo questa po' poco piu molto ancora metti fai per favore perfavore subito adesso ora "
    "aurora ehi ok puoi potresti grazie".split()
)
_FILLER_EN = frozenset(
    "the a an my this it of to on bit little more much turn make please now just can you could would hey ok "
    "thanks".split()
)


def _vocabulary(language: str) -> FrozenSet[str]:
    words = {word for action in ACTIONS.values() for phrase in action.phrases[language] for word in phrase.split()}
    return frozenset(words) | (_FILLER_IT if language == "it" else _FILLER_EN)


_VOCABULARY = {"it": _vocabulary("it"), "en": _vocabulary("en")}


def language_of(words: Sequence[str]) -> str:
    """'en' when more of the words are English than Italian, else 'it'."""
    english = sum(word in _VOCABULARY["en"] for word in words)
    italian = sum(word in _VOCABULARY["it"] for word in words)
    return "en" if english > italian else "it"


def _fits(words: Sequence[str], cues: Tuple[FrozenSet[str], ...]) -> bool:
    if not cues or not all(any(word in group for word in words) for group in cues):
        return False
    known = frozenset().union(*cues) | _FILLER_IT | _FILLER_EN
    return all(word in known for word in words)


def recognize(words: Sequence[str]) -> Optional[Tuple[str, str]]:
    """(action id, language) when the words say exactly one control, else None."""
    if not words or len(words) > MAX_WORDS or words[0] in QUESTION_STARTS:
        return None
    found = [ident for ident, action in ACTIONS.items() if _fits(words, action.cues)]
    if len(found) != 1:
        return None
    return found[0], language_of(words)


__all__ = ["MAX_WORDS", "QUESTION_STARTS", "language_of", "recognize"]
