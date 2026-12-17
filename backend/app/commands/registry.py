"""
@file backend/app/commands/registry.py
@description The one list of Aurora's base commands, read like a terminal's.

Two tables, each the only place its facts live:

- COMMANDS: what can be typed, "/apri Spotify" or "apri Spotify": names in
  Italian and English, how the command runs (instant, model, interface),
  whether it takes words and what the usage line says. The slash menu
  (GET /api/instant/commands), "/aiuto" and the usage answers come from it.
- ACTIONS: what the computer's controls do (volume, media keys, screen lock,
  screenshot, pomodoro): the tool and its arguments, the reply key, the fixed
  sentences that run them, and the cue words that recognize a natural
  variation ("alza un po' il volume") with no model and no embeddings.

Adding a command is one entry here; the parser, the matcher, the help and
the menu follow.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, FrozenSet, Literal, Mapping, Optional, Tuple, TypeVar

Kind = Literal["instant", "model", "interface"]
Args = Literal["none", "optional", "required"]
Where = Literal["anywhere", "computer"]
Language = Literal["it", "en"]


@dataclass(frozen=True)
class Slash:
    """One command: its id, its names, how it runs, what it needs and how it is used."""

    id: str
    it: str
    en: str
    kind: Kind
    # Whether it takes words after the name, and if it must.
    args: Args = "none"
    where: Where = "anywhere"
    # instant: the sentence the matcher recognizes, per language, {args} for the words.
    sentence: Optional[Mapping[str, str]] = None
    # The usage line, per language, for a command that takes words.
    usage: Optional[Mapping[str, str]] = None

    def name(self, language: str) -> str:
        return self.it if language == "it" else self.en


T = TypeVar("T")


def _both(it: T, en: T) -> Dict[str, T]:
    return {"it": it, "en": en}


# fmt: off
COMMANDS: Tuple[Slash, ...] = (
    Slash("help", "aiuto", "help", "interface"),
    Slash("new", "nuova", "new", "interface"),
    Slash("voice", "voce", "voice", "interface"),
    Slash("stop", "ferma", "stop", "instant"),
    Slash(
        "open", "apri", "open", "instant", "required", "computer", _both("apri {args}", "open {args}"),
        _both("/apri Spotify, oppure /apri Download", "/open Spotify, or /open Downloads"),
    ),
    Slash(
        "close", "chiudi", "close", "instant", "required", "computer", _both("chiudi {args}", "close {args}"),
        _both(
            "/chiudi Spotify, oppure /chiudi -f Spotify se non risponde",
            "/close Spotify, or /close -f Spotify when it does not answer",
        ),
    ),
    Slash(
        "apps", "app", "apps", "instant", "optional", "computer", None,
        _both("/app, oppure /app foto", "/apps, or /apps photo"),
    ),
    Slash(
        "volume", "volume", "volume", "instant", "required", "computer", None,
        _both(
            "/volume su, /volume giù, /volume muto o /volume 40",
            "/volume up, /volume down, /volume mute or /volume 40",
        ),
    ),
    Slash("pause", "pausa", "pause", "instant", "none", "computer", _both("pausa", "pause")),
    Slash("next", "avanti", "next", "instant", "none", "computer", _both("canzone successiva", "next song")),
    Slash(
        "previous", "indietro", "previous", "instant", "none", "computer",
        _both("canzone precedente", "previous song"),
    ),
    Slash("lock", "blocca", "lock", "instant", "none", "computer", _both("blocca lo schermo", "lock the screen")),
    Slash(
        "screenshot", "screenshot", "screenshot", "instant", "none", "computer",
        _both("fai uno screenshot", "take a screenshot"),
    ),
    Slash(
        "timer", "timer", "timer", "instant", "required", "anywhere", None,
        _both(
            "/timer 10 (minuti), /timer 1h30m, oppure /timer 30 secondi",
            "/timer 10 (minutes), /timer 1h30m, or /timer 30 seconds",
        ),
    ),
    Slash(
        "remind", "ricordami", "remind", "instant", "required", "anywhere",
        _both("ricordami {args}", "remind me {args}"),
        _both(
            "/ricordami tra 10 minuti di chiamare Marco, oppure /ricordami alle 18 di uscire",
            "/remind in 10 minutes to call Marco, or /remind at 6 pm to leave",
        ),
    ),
    Slash(
        "pomodoro", "pomodoro", "pomodoro", "instant", "none", "anywhere",
        _both("avvia un pomodoro", "start a pomodoro"),
    ),
    Slash(
        "search", "cerca", "search", "model", "required",
        usage=_both("/cerca il meteo a Lisbona", "/search the weather in Lisbon"),
    ),
    Slash("summarize", "riassumi", "summarize", "model"),
)
# fmt: on

# name -> (command, its language; None when both languages say it the same way, like "timer").
BY_NAME: Dict[str, Tuple[Slash, Optional[str]]] = {}
for _command in COMMANDS:
    for _language in ("it", "en"):
        BY_NAME[_command.name(_language)] = (_command, None if _command.it == _command.en else _language)

# "/volume <word>": word -> (language, the sentence the matcher knows).
VOLUME_WORDS: Dict[str, Tuple[str, str]] = {
    "su": ("it", "alza il volume"),
    "giu": ("it", "abbassa il volume"),
    "giù": ("it", "abbassa il volume"),
    "muto": ("it", "muto"),
    "up": ("en", "volume up"),
    "down": ("en", "volume down"),
    "mute": ("en", "mute"),
}


@dataclass(frozen=True)
class Action:
    """
    A control of the computer. `cues` are groups of words: a short sentence
    is this action when each group has a word in it and every other word is
    filler ("alza un po' il volume": "alza" and "volume").
    """

    tool: str
    arguments: Mapping[str, object]
    reply: str
    phrases: Mapping[str, Tuple[str, ...]]
    cues: Tuple[FrozenSet[str], ...] = ()
    # The tool's arguments carry the language spoken (the pomodoro's alerts).
    spoken: bool = field(default=False)


def _words(text: str) -> FrozenSet[str]:
    return frozenset(text.split())


_SOUND = _words("volume audio suono sound")
_TRACK = _words("canzone brano traccia musica song track music")
_SCREEN = _words("schermo schermata screen display")

# fmt: off
ACTIONS: Dict[str, Action] = {
    "volume_up": Action(
        "media_control", {"action": "volume_up"}, "volume_up",
        _both(
            ("alza il volume", "alza volume", "volume su", "piu volume", "aumenta il volume"),
            ("volume up", "turn up the volume", "turn the volume up", "louder"),
        ),
        (_SOUND, _words("alza alzare alzo aumenta aumentare alto forte up raise increase louder higher")),
    ),
    "volume_down": Action(
        "media_control", {"action": "volume_down"}, "volume_down",
        _both(
            ("abbassa il volume", "abbassa volume", "volume giu", "meno volume", "diminuisci il volume"),
            ("volume down", "turn down the volume", "turn the volume down", "quieter"),
        ),
        (_SOUND, _words("abbassa abbassare abbasso diminuisci diminuire basso down lower decrease quieter")),
    ),
    "mute": Action(
        "media_control", {"action": "mute"}, "mute",
        _both(
            ("muto", "silenzia", "togli l' audio", "togli audio", "metti muto", "rimetti l' audio"),
            ("mute", "unmute"),
        ),
        (_SOUND, _words("togli muto silenzia disattiva rimetti riattiva mute unmute silence")),
    ),
    "play_pause": Action(
        "media_control", {"action": "play_pause"}, "play_pause",
        _both(
            ("pausa", "metti in pausa", "metti pausa", "riprendi", "riprendi la musica", "fai ripartire la musica",
             "play"),
            ("pause", "pause the music", "resume", "resume the music"),
        ),
        (_TRACK, _words("pausa riprendi riproduci ferma pause resume play stop")),
    ),
    "next": Action(
        "media_control", {"action": "next"}, "next",
        _both(
            ("canzone successiva", "prossima canzone", "brano successivo", "prossimo brano", "salta canzone", "salta"),
            ("next song", "next track", "skip song", "skip"),
        ),
        (_TRACK, _words("successiva successivo prossima prossimo salta next skip")),
    ),
    "previous": Action(
        "media_control", {"action": "previous"}, "previous",
        _both(
            ("canzone precedente", "brano precedente", "torna alla canzone prima"),
            ("previous song", "previous track"),
        ),
        (_TRACK, _words("precedente previous")),
    ),
    "lock_screen": Action(
        "lock_screen", {}, "screen_locked",
        _both(
            ("blocca lo schermo", "blocca schermo", "blocca il pc", "blocca il computer"),
            ("lock the screen", "lock screen", "lock my computer", "lock the computer"),
        ),
        (_words("blocca bloccare lock"), _SCREEN | _words("pc computer")),
    ),
    "take_screenshot": Action(
        "take_screenshot", {}, "screenshot",
        _both(
            ("fai uno screenshot", "screenshot", "cattura lo schermo", "fai una foto dello schermo"),
            ("take a screenshot", "screenshot"),
        ),
        (_words("cattura catturare foto capture screenshot"), _SCREEN | _words("screenshot")),
    ),
    "start_pomodoro": Action(
        "start_pomodoro", {}, "pomodoro",
        _both(
            ("avvia un pomodoro", "avvia il pomodoro", "avvia timer pomodoro", "avvia un timer pomodoro",
             "inizia un pomodoro", "timer pomodoro"),
            ("start a pomodoro", "start the pomodoro", "start a pomodoro timer", "set a pomodoro timer",
             "pomodoro timer"),
        ),
        (_words("pomodoro"), _words("avvia inizia comincia parti start begin")),
        spoken=True,
    ),
}
# fmt: on

__all__ = ["ACTIONS", "BY_NAME", "COMMANDS", "VOLUME_WORDS", "Action", "Slash"]
