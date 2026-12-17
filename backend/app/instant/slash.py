"""
@file backend/app/instant/slash.py
@description Slash commands (roadmap point 13, ADR-113): "/timer 10",
"/apri Spotify", "/volume su". Typed at the start of a command, they say
exactly what to do, so they never need a model to be understood.

Three kinds:
- **instant**: run at once through the instant commands' path (ADR-035:
  Tool Gateway, policy, audit), with no model, no Critic, no cost. They run
  with no model connected at all. When one cannot run (an unknown app, a
  computer control in a container, words it does not take) the answer says
  why and how it is used: it never falls to the engine, which may have no
  model.
- **model**: a short way to ask the engine ("/cerca", "/riassumi"); they
  need a model, and the menu says so.
  "/ferma" ("/stop") stops this conversation's running work, like the
  Stop button of each run (the old "/stop" only said it did).
- **interface**: done by the app itself ("/nuova", "/voce", "/aiuto"). The
  Nucleo runs them without sending anything; one that reaches the engine
  anyway (by voice, or from another client) is answered here.

Each command has an Italian and an English name; both work in either
language, and the answer follows the name used (the interface's language
when the two are the same word, like "/timer").

Something that only looks like a command is not one: "/home/marco/note.txt"
(a path, a second "/") goes to the engine as before.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any, Dict, Literal, Optional, Tuple

Kind = Literal["instant", "model", "interface"]
Where = Literal["anywhere", "computer"]

# "/word" or "/word rest", the word in letters only: a path is not a command.
_COMMAND = re.compile(r"^/([^\W\d_]+)(?:\s+(.*))?$", re.DOTALL)


@dataclass(frozen=True)
class Slash:
    """One command: its id, its names, how it runs and what it needs."""

    id: str
    it: str
    en: str
    kind: Kind
    # Whether it takes words after the name, and if it must.
    args: Literal["none", "optional", "required"] = "none"
    where: Where = "anywhere"
    # instant: the sentence the instant commands' matcher recognizes,
    # per language, with {args} for the words after the name.
    sentence: Optional[Dict[str, str]] = None


COMMANDS: Tuple[Slash, ...] = (
    Slash("help", "aiuto", "help", "interface"),
    Slash("new", "nuova", "new", "interface"),
    Slash("voice", "voce", "voice", "interface"),
    Slash("stop", "ferma", "stop", "instant"),
    Slash("open", "apri", "open", "instant", "required", "computer", {"it": "apri {args}", "en": "open {args}"}),
    Slash("volume", "volume", "volume", "instant", "required", "computer"),
    Slash("pause", "pausa", "pause", "instant", "none", "computer", {"it": "pausa", "en": "pause"}),
    Slash("next", "avanti", "next", "instant", "none", "computer", {"it": "canzone successiva", "en": "next song"}),
    Slash(
        "previous",
        "indietro",
        "previous",
        "instant",
        "none",
        "computer",
        {"it": "canzone precedente", "en": "previous song"},
    ),
    Slash(
        "lock", "blocca", "lock", "instant", "none", "computer", {"it": "blocca lo schermo", "en": "lock the screen"}
    ),
    Slash(
        "screenshot",
        "screenshot",
        "screenshot",
        "instant",
        "none",
        "computer",
        {"it": "fai uno screenshot", "en": "take a screenshot"},
    ),
    Slash("timer", "timer", "timer", "instant", "required"),
    Slash(
        "remind",
        "ricordami",
        "remind",
        "instant",
        "required",
        "anywhere",
        {"it": "ricordami {args}", "en": "remind me {args}"},
    ),
    Slash(
        "pomodoro",
        "pomodoro",
        "pomodoro",
        "instant",
        "none",
        "anywhere",
        {"it": "avvia un pomodoro", "en": "start a pomodoro"},
    ),
    Slash("search", "cerca", "search", "model", "required"),
    Slash("summarize", "riassumi", "summarize", "model"),
)

_BY_NAME: Dict[str, Tuple[Slash, Optional[str]]] = {}
for _command in COMMANDS:
    for _language, _name in (("it", _command.it), ("en", _command.en)):
        # A name that is the same in both languages ("timer") has no language of its own.
        _BY_NAME[_name] = (_command, None if _command.it == _command.en else _language)

_VOLUME: Dict[str, Tuple[str, str]] = {
    # word -> (language, the sentence the matcher knows)
    "su": ("it", "alza il volume"),
    "giu": ("it", "abbassa il volume"),
    "giù": ("it", "abbassa il volume"),
    "muto": ("it", "muto"),
    "up": ("en", "volume up"),
    "down": ("en", "volume down"),
    "mute": ("en", "mute"),
}

_MODEL_PROMPTS = {
    "search": {
        "it": "Cerca sul web e rispondi con le fonti: {args}",
        "en": "Search the web and answer with the sources: {args}",
    },
    "summarize": {
        "it": "Riassumi questa conversazione in pochi punti.",
        "en": "Summarize this conversation in a few points.",
    },
}
_MODEL_FOCUS = {
    "it": "Riassumi questa conversazione in pochi punti, soprattutto: {args}",
    "en": "Summarize this conversation in a few points, above all: {args}",
}


@dataclass(frozen=True)
class Parsed:
    """A typed command: what it is (None: no such command), its words and language."""

    name: str
    command: Optional[Slash]
    args: str
    language: Optional[str]


def parse(text: str) -> Optional[Parsed]:
    """The slash command this text is, or None when it is not one."""
    found = _COMMAND.match(text.strip())
    if found is None:
        return None
    name = found.group(1).lower()
    args = (found.group(2) or "").strip()
    command, language = _BY_NAME.get(name, (None, None))
    return Parsed(name=name, command=command, args=args, language=language)


def _timer_sentence(args: str, language: str) -> Optional[str]:
    words = args.split()
    if len(words) == 1 and re.fullmatch(r"\d+(?:[.,]\d+)?", words[0]):
        # "/timer 10": minutes, like the menu says.
        one = words[0] == "1"
        if language == "it":
            return f"timer di {words[0]} {'minuto' if one else 'minuti'}"
        return f"timer for {words[0]} {'minute' if one else 'minutes'}"
    if not words:
        return None
    return f"timer di {args}" if language == "it" else f"timer for {args}"


def sentence(parsed: Parsed, language: str) -> Optional[str]:
    """
    The sentence the instant commands' matcher recognizes for this command,
    or None when its words do not fit (the answer then says how it is used).
    """
    command = parsed.command
    if command is None or command.kind != "instant":
        return None
    if command.args == "required" and not parsed.args:
        return None
    if command.args == "none" and parsed.args:
        return None
    if command.id == "volume":
        found = _VOLUME.get(parsed.args.lower())
        return found[1] if found else None
    if command.id == "timer":
        return _timer_sentence(parsed.args, language)
    if command.sentence is None:
        return None
    return command.sentence[language].format(args=parsed.args)


def model_prompt(parsed: Parsed, language: str) -> Optional[str]:
    """What a model command asks the engine, or None when its words are missing."""
    command = parsed.command
    if command is None or command.kind != "model":
        return None
    if command.args == "required" and not parsed.args:
        return None
    if command.id == "summarize" and parsed.args:
        return _MODEL_FOCUS[language].format(args=parsed.args)
    return _MODEL_PROMPTS[command.id][language].format(args=parsed.args)


def name_in(command: Slash, language: str) -> str:
    return command.it if language == "it" else command.en


REPLIES: Dict[str, Dict[str, str]] = {
    "it": {
        "unknown": "Non conosco il comando /{name}. Scrivi /aiuto per vedere quelli che ci sono.",
        "usage": "Si usa così: {usage}.",
        "no_words": "/{name} non vuole altre parole: scrivi solo /{name}.",
        "computer": "/{name} agisce sul computer, ma qui ÆHub non è sul tuo PC.",
        "not_found": "Non trovo un'app o una cartella chiamata «{args}».",
        "not_instant": "/{name} non si può fare subito qui: scrivilo senza la barra e lo chiedo al modello.",
        "app_only": "/{name} si usa dalla barra dei comandi dell'app.",
        "help": "Comandi: {names}. Quelli che usano il modello: {model}.",
        "stopped": "Fermo il lavoro in corso di questa conversazione ({count}).",
        "nothing_to_stop": "Niente da fermare: in questa conversazione non c'è lavoro in corso.",
    },
    "en": {
        "unknown": "I don't know the command /{name}. Type /help to see the ones there are.",
        "usage": "Use it like this: {usage}.",
        "no_words": "/{name} takes no other words: type just /{name}.",
        "computer": "/{name} acts on the computer, but here ÆHub is not on your PC.",
        "not_found": "I can't find an app or a folder called “{args}”.",
        "not_instant": "/{name} can't run at once here: type it without the slash and I'll ask the model.",
        "app_only": "/{name} works from the app's command bar.",
        "help": "Commands: {names}. The ones that use the model: {model}.",
        "stopped": "Stopping the work running in this conversation ({count}).",
        "nothing_to_stop": "Nothing to stop: no work is running in this conversation.",
    },
}

USAGE: Dict[str, Dict[str, str]] = {
    "it": {
        "open": "/apri Spotify, oppure /apri Download",
        "volume": "/volume su, /volume giù o /volume muto",
        "timer": "/timer 10 (minuti), oppure /timer 30 secondi",
        "remind": "/ricordami tra 10 minuti di chiamare Marco, oppure /ricordami alle 18 di uscire",
        "search": "/cerca il meteo a Lisbona",
    },
    "en": {
        "open": "/open Spotify, or /open Downloads",
        "volume": "/volume up, /volume down or /volume mute",
        "timer": "/timer 10 (minutes), or /timer 30 seconds",
        "remind": "/remind in 10 minutes to call Marco, or /remind at 6 pm to leave",
        "search": "/search the weather in Lisbon",
    },
}


def _answer(text: str, tool: str, started: float, success: bool = False) -> Dict[str, Any]:
    """An answer in the instant commands' shape (ADR-035), made here with no tool run."""
    return {
        "text": text,
        "tool": tool,
        "arguments": {},
        "success": success,
        "audit_id": None,
        "ms": round((time.perf_counter() - started) * 1000),
    }


def _wrong_words(parsed: Parsed, command: Slash, language: str) -> str:
    replies = REPLIES[language]
    name = name_in(command, language)
    if command.args == "none":
        return replies["no_words"].format(name=name)
    return replies["usage"].format(usage=USAGE[language].get(command.id, f"/{name}"))


def _stop(principal: Any, session_id: str, language: str, started: float) -> Dict[str, Any]:
    """Cancel this conversation's live runs of this principal, like each run's Stop."""
    from app.agent_engine.control import run_registry

    workspace = getattr(principal, "workspace_id", "") or ""
    owner = str(getattr(principal, "id", "") or "")
    runs = [
        live for live in run_registry.active(workspace) if live.session_id == session_id and live.principal_id == owner
    ]
    for live in runs:
        run_registry.cancel(live.run_id, reason=f"Stopped with /stop by {owner}.")
    if not runs:
        return _answer(REPLIES[language]["nothing_to_stop"], "slash_stop", started, success=True)
    return _answer(REPLIES[language]["stopped"].format(count=len(runs)), "slash_stop", started, success=True)


def _help(language: str) -> str:
    names = ", ".join(f"/{name_in(command, language)}" for command in COMMANDS)
    model = ", ".join(f"/{name_in(command, language)}" for command in COMMANDS if command.kind == "model")
    return REPLIES[language]["help"].format(names=names, model=model)


async def run(
    parsed: Parsed, principal: Any, session_id: str, input_channel: str = "text"
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    (answer, None) when the command is done or refused here, with no model;
    (None, prompt) when it is a model command: the prompt goes to the engine.
    """
    from app.core.interface import interface_language
    from app.instant.apps import in_container
    from app.instant.runner import try_instant

    started = time.perf_counter()
    language = parsed.language or interface_language()
    replies = REPLIES[language]
    command = parsed.command
    if command is None:
        return _answer(replies["unknown"].format(name=parsed.name), "slash_unknown", started), None

    if command.kind == "interface":
        if command.id == "help":
            return _answer(_help(language), "slash_help", started, success=True), None
        return _answer(replies["app_only"].format(name=parsed.name), "slash_interface", started), None

    if command.kind == "model":
        prompt = model_prompt(parsed, language)
        if prompt is None:
            return _answer(_wrong_words(parsed, command, language), "slash_usage", started), None
        return None, prompt

    if command.id == "stop":
        if parsed.args:
            return _answer(_wrong_words(parsed, command, language), "slash_usage", started), None
        return _stop(principal, session_id, language, started), None

    said = sentence(parsed, language)
    if said is None:
        return _answer(_wrong_words(parsed, command, language), "slash_usage", started), None
    if command.where == "computer" and in_container():
        return _answer(replies["computer"].format(name=parsed.name), "slash_computer", started), None

    done = await try_instant(said, principal, session_id, input_channel, explicit=True)
    if done is not None:
        return done, None
    if command.id == "open":
        return _answer(replies["not_found"].format(args=parsed.args), "slash_not_found", started), None
    if command.id in ("timer", "remind"):
        return _answer(_wrong_words(parsed, command, language), "slash_usage", started), None
    return _answer(replies["not_instant"].format(name=parsed.name), "slash_not_instant", started), None


__all__ = ["COMMANDS", "REPLIES", "USAGE", "Parsed", "Slash", "model_prompt", "name_in", "parse", "run", "sentence"]
