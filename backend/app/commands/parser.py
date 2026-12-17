"""
@file backend/app/commands/parser.py
@description Reads a base command like a terminal line: a name, then its words.

"/timer 10" and "timer 10", "/volume su" and "volume su", "/apri Spotify"
and "apri Spotify" are the same command. With the slash every command can be
typed (an unknown name is answered with the way to see the others); without
it only an instant command that takes words is read this way, so a plain
word ("indietro", "ferma") stays a sentence for the matcher or the engine.

Something that only looks like a command is not one: "/home/marco/note.txt"
(a path, a second "/") goes to the engine as before.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from app.commands.registry import BY_NAME, VOLUME_WORDS, Slash

# "/word" or "/word rest", the word in letters only: a path is not a command.
_LINE = re.compile(r"^(/)?([^\W\d_]+)(?:\s+(.*))?$", re.DOTALL)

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
    found = _LINE.match(text.strip())
    if found is None or not found.group(1):
        return None
    return _parsed(found)


def parse_bare(text: str) -> Optional[Parsed]:
    """
    "volume su", "timer 10": an instant command that takes words, typed with
    no slash; None for anything else.
    """
    found = _LINE.match(text.strip())
    if found is None or found.group(1) or not found.group(3):
        return None
    parsed = _parsed(found)
    command = parsed.command
    if command is None or command.kind != "instant" or command.args == "none":
        return None
    return parsed


def _parsed(found: re.Match[str]) -> Parsed:
    name = found.group(2).lower()
    command, language = BY_NAME.get(name, (None, None))
    return Parsed(name=name, command=command, args=(found.group(3) or "").strip(), language=language)


# "1h30m", "45s", "2h", "1h 30m": a duration typed like a terminal.
_DURATION = re.compile(r"^(?:(\d{1,3})h)?(?:(\d{1,4})m(?:in)?)?(?:(\d{1,5})s)?$")


def _duration_sentence(args: str, language: str) -> Optional[str]:
    found = _DURATION.fullmatch(args.replace(" ", "").lower())
    if found is None or not any(found.groups()):
        return None
    hours, minutes, seconds = (int(part or 0) for part in found.groups())
    total = hours * 3600 + minutes * 60 + seconds
    if total % 60:
        return f"timer di {total} secondi" if language == "it" else f"timer for {total} seconds"
    return _timer_sentence(str(total // 60), language)


def _timer_sentence(args: str, language: str) -> Optional[str]:
    duration = _duration_sentence(args, language) if re.search(r"\d[hms]", args.lower()) else None
    if duration is not None:
        return duration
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


def _fits(command: Slash, args: str) -> bool:
    return not (command.args == "required" and not args) and not (command.args == "none" and args)


def sentence(parsed: Parsed, language: str) -> Optional[str]:
    """
    The sentence the instant commands' matcher recognizes for this command,
    or None when its words do not fit (the answer then says how it is used).
    """
    command = parsed.command
    if command is None or command.kind != "instant" or not _fits(command, parsed.args):
        return None
    if command.id == "volume":
        if re.fullmatch(r"\d{1,3}%?", parsed.args) and int(parsed.args.rstrip("%")) <= 100:
            level = parsed.args.rstrip("%")
            return f"volume al {level}" if language == "it" else f"volume to {level}"
        found = VOLUME_WORDS.get(parsed.args.lower())
        return found[1] if found else None
    if command.id == "timer":
        return _timer_sentence(parsed.args, language)
    if command.sentence is None:
        return None
    return command.sentence[language].format(args=parsed.args)


def terminal_sentence(text: str, language: str) -> Optional[str]:
    """The matcher's sentence for a command typed with no slash ("timer 10"), or None."""
    parsed = parse_bare(text)
    return sentence(parsed, parsed.language or language) if parsed else None


def model_prompt(parsed: Parsed, language: str) -> Optional[str]:
    """What a model command asks the engine, or None when its words are missing."""
    command = parsed.command
    if command is None or command.kind != "model" or (command.args == "required" and not parsed.args):
        return None
    if command.id == "summarize" and parsed.args:
        return _MODEL_FOCUS[language].format(args=parsed.args)
    return _MODEL_PROMPTS[command.id][language].format(args=parsed.args)


__all__ = ["Parsed", "model_prompt", "parse", "parse_bare", "sentence", "terminal_sentence"]
