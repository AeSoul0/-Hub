"""
@file backend/app/instant/runner.py
@description Runs an instant command before the engine is even started (V1, ADR-035).

try_instant() is called first for every text or spoken command. When the
sentence is a recognized simple command, the tool runs at once through the
Tool Gateway (policy, audit) and the answer is a fixed sentence in the
language the user spoke: no model, no Critic, no cost. Otherwise it returns
None and the command goes to the engine unchanged.

A command whose tool needs an approval, or a tool not available here (no
apps listed, ÆHub in a container, no home devices), is left to the engine.

"apri <app>" also opens an app installed on the computer that is not in the
owner's list (ADR-093). That is not a registered tool, so the model is never
offered it: it runs through the Gateway as `open_installed_app`, with
open_app's risk, policy and audit.
Volume, media keys, screen lock and screenshots act on this computer, so in
a container they go to the engine too, which says it cannot (N4); timers
and reminders work everywhere.
"""

from __future__ import annotations

import logging
import time
import uuid
from threading import Lock
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.commands.parser import terminal_sentence
from app.core.interface import interface_language
from app.core.runtime_config import config_value
from app.instant import installed_apps
from app.instant.apps import configured_apps, in_container
from app.instant.matcher import InstantCommand, match, normalize

logger = logging.getLogger(__name__)

SETTING = "AEHUB_INSTANT_COMMANDS"

REPLIES: Dict[str, Dict[str, str]] = {
    "it": {
        "open_app": "Apro {name}.",
        "clarify_app": "Ho trovato più app che potrebbero corrispondere: {name}. Quale vuoi aprire?",
        "clarify_app_one": "Non sono sicura: intendi {name}?",
        "open_folder": "Apro la cartella {name}.",
        "light_on": "{name}: luce accesa.",
        "light_off": "{name}: luce spenta.",
        "locked": "{name}: chiusa a chiave.",
        "volume_up": "Alzo il volume.",
        "volume_down": "Abbasso il volume.",
        "volume_set": "Volume al {name}%.",
        "mute": "Fatto: muto.",
        "play_pause": "Fatto: play/pausa.",
        "next": "Canzone successiva.",
        "previous": "Canzone precedente.",
        "screen_locked": "Blocco lo schermo.",
        "screenshot": "Screenshot salvato nella cartella di lavoro.",
        "timer": "Timer di {name} avviato.",
        "pomodoro": "Pomodoro avviato. 25 minuti di lavoro e 5 minuti di pausa.",
        "reminder_in": "Te lo ricordo tra {name}.",
        "reminder_at": "Te lo ricordo alle {name}.",
        "confirm_close": "Chiudo {name}? Rispondi sì per confermare: se c'è qualcosa da salvare, te lo chiede.",
        "closed_app": "Chiudo {name}.",
        "close_cancelled": "Va bene, non chiudo {name}.",
        "failed": "Non ci sono riuscita: {error}",
    },
    "en": {
        "open_app": "Opening {name}.",
        "clarify_app": "I found multiple apps that might match: {name}. Which one should I open?",
        "clarify_app_one": "I'm not sure: did you mean {name}?",
        "open_folder": "Opening the {name} folder.",
        "light_on": "{name}: light on.",
        "light_off": "{name}: light off.",
        "locked": "{name}: locked.",
        "volume_up": "Volume up.",
        "volume_down": "Volume down.",
        "volume_set": "Volume at {name}%.",
        "mute": "Done: mute.",
        "play_pause": "Done: play/pause.",
        "next": "Next song.",
        "previous": "Previous song.",
        "screen_locked": "Locking the screen.",
        "screenshot": "Screenshot saved in the working folder.",
        "timer": "Timer of {name} started.",
        "pomodoro": "Pomodoro started. 25 minutes of focus and a 5-minute break.",
        "reminder_in": "I'll remind you in {name}.",
        "reminder_at": "I'll remind you at {name}.",
        "confirm_close": "Close {name}? Answer yes to confirm: if there is something to save, it will ask.",
        "closed_app": "Closing {name}.",
        "close_cancelled": "All right, I won't close {name}.",
        "failed": "I couldn't do it: {error}",
    },
}


def enabled() -> bool:
    return (config_value(SETTING) or "on") == "on"


def _home_devices() -> Tuple[List[Tuple[str, str]], List[Tuple[str, str]]]:
    """(id, name) of the declared lights and locks; none when the file is invalid."""
    from app.home.devices import DeviceConfigError
    from app.home.store import load_devices

    try:
        devices = load_devices()
    except DeviceConfigError:
        return [], []
    lights = [(device.id, device.name) for device in devices.values() if device.type == "light"]
    locks = [(device.id, device.name) for device in devices.values() if device.type == "lock"]
    return lights, locks


_CLARIFICATION_TTL_SECONDS = 120.0
_MAX_CLARIFICATIONS = 64
# (when, kind, choices, language): kind "app" asks which app to open, "close" asks to confirm a close.
_CLARIFICATIONS: Dict[Tuple[str, str], Tuple[float, str, List[str], str]] = {}
_CLARIFICATIONS_LOCK = Lock()

_ORDINALS: Dict[str, int] = {
    "1": 0,
    "uno": 0,
    "una": 0,
    "primo": 0,
    "prima": 0,
    "one": 0,
    "first": 0,
    "2": 1,
    "due": 1,
    "secondo": 1,
    "seconda": 1,
    "two": 1,
    "second": 1,
    "3": 2,
    "tre": 2,
    "terzo": 2,
    "terza": 2,
    "three": 2,
    "third": 2,
    "4": 3,
    "quattro": 3,
    "quarto": 3,
    "quarta": 3,
    "four": 3,
    "fourth": 3,
}
_CONFIRM_WORDS = frozenset({"si", "yes", "ok", "okay", "esatto", "confermo", "apri", "open", "certo", "sure"})
_YES = frozenset({"si", "yes", "ok", "okay", "esatto", "confermo", "certo", "sure", "chiudi", "close", "vai", "go"})
_NO = frozenset({"no", "annulla", "lascia", "lascia stare", "cancel", "stop", "nope", "non chiudere", "don't"})


def _clarification_key(principal: Any, session_id: str) -> Tuple[str, str]:
    principal_id = str(getattr(principal, "id", "") or "")
    return (principal_id, session_id)


def _save_clarification(
    principal: Any, session_id: str, choices: Sequence[str], language: str, kind: str = "app"
) -> None:
    key = _clarification_key(principal, session_id)
    now = time.monotonic()
    with _CLARIFICATIONS_LOCK:
        expired = [k for k, entry in _CLARIFICATIONS.items() if now - entry[0] > _CLARIFICATION_TTL_SECONDS]
        for k in expired:
            del _CLARIFICATIONS[k]
        if len(_CLARIFICATIONS) >= _MAX_CLARIFICATIONS:
            oldest = min(_CLARIFICATIONS, key=lambda k: _CLARIFICATIONS[k][0])
            del _CLARIFICATIONS[oldest]
        _CLARIFICATIONS[key] = (now, kind, list(choices), language)


def _pop_clarification(principal: Any, session_id: str) -> Optional[Tuple[str, List[str], str]]:
    key = _clarification_key(principal, session_id)
    now = time.monotonic()
    with _CLARIFICATIONS_LOCK:
        entry = _CLARIFICATIONS.pop(key, None)
    if entry is None or now - entry[0] > _CLARIFICATION_TTL_SECONDS:
        return None
    return entry[1], entry[2], entry[3]


def _resolve_clarification(text: str, choices: Sequence[str], language: str) -> Optional[InstantCommand]:
    words = [word for word in normalize(text).split() if word not in {"il", "lo", "la", "l'", "the", "apri", "open"}]
    if not words:
        return None
    if len(choices) == 1 and len(words) == 1 and words[0] in _CONFIRM_WORDS:
        chosen = choices[0]
        return InstantCommand("open_installed_app", {"app": chosen}, "open_app", chosen, language)
    if len(words) == 1 and words[0] in _ORDINALS:
        index = _ORDINALS[words[0]]
        if 0 <= index < len(choices):
            chosen = choices[index]
            return InstantCommand("open_installed_app", {"app": chosen}, "open_app", chosen, language)
    said = " ".join(words)
    exact = [choice for choice in choices if installed_apps.spoken(choice) == said]
    if len(exact) == 1:
        return InstantCommand("open_installed_app", {"app": exact[0]}, "open_app", exact[0], language)
    partial = [
        choice
        for choice in choices
        if said in installed_apps.spoken(choice) or installed_apps.spoken(choice).startswith(said)
    ]
    if len(partial) == 1:
        return InstantCommand("open_installed_app", {"app": partial[0]}, "open_app", partial[0], language)
    return None


def recognize(text: str, explicit: bool = False) -> Optional[InstantCommand]:
    """
    The instant command the text is, against what the user declared, or None.
    explicit: a slash command (ADR-113), run even with the guessing from
    sentences switched off.
    """
    if not enabled() and not explicit:
        return None
    lights, locks = _home_devices()
    declared: Dict[str, Any] = {"apps": configured_apps(), "lights": lights, "locks": locks}
    # "timer 10", "volume su": a base command typed like a terminal line, then the sentence as said.
    sentences = [text]
    said = terminal_sentence(text, interface_language())
    if said is not None:
        sentences.insert(0, said)
    if in_container():
        return _first(sentences, declared)

    resolved: Dict[str, installed_apps.AppMatch] = {}

    def _lookup(words: str) -> installed_apps.AppMatch:
        if words not in resolved:
            resolved[words] = installed_apps.resolve(words)
        return resolved[words]

    def _installed_name(words: str) -> Optional[str]:
        found = _lookup(words).app
        return found.name if found else None

    def _installed_choices(words: str) -> Sequence[str]:
        result = _lookup(words)
        return [candidate.name for candidate in result.candidates] if result.ambiguous else ()

    return _first(sentences, {**declared, "installed": _installed_name, "installed_choices": _installed_choices})


def _first(sentences: Sequence[str], declared: Dict[str, Any]) -> Optional[InstantCommand]:
    for sentence in sentences:
        found = match(sentence, **declared)
        if found is not None:
            return found
    return None


def installed_app_spec() -> Any:
    """
    The Gateway's view of opening an installed app: open_app's contract
    (MEDIUM risk, no approval), under its own name in the audit.
    """
    from app.runtime.direct_tool import tool_spec

    base = tool_spec("open_folder")  # the apps skill is offered here: not in a container
    return base.model_copy(
        update={
            "name": "open_installed_app",
            "description": "Open an app installed on this computer, named by the owner (instant command).",
            "risk_level": "MEDIUM",
            "input_schema": {
                "type": "object",
                "properties": {"app": {"type": "string", "description": "The app's name in the system's menu."}},
                "required": ["app"],
            },
        }
    )


async def _open_installed(app: str) -> str:
    import asyncio

    from app.instant.apps import LaunchError

    found = installed_apps.find(app)
    if found is None:
        raise LaunchError(f"'{app}' is not installed on this computer.")
    await asyncio.to_thread(installed_apps.open_installed, found)
    return f"Opened {found.name}."


def confirmed_close_spec() -> Any:
    """
    The Gateway's view of a close the owner confirmed with a "sì": close_app's
    contract (MEDIUM risk) without its approval card, which the "sì" replaced,
    under its own name in the audit.
    """
    from app.runtime.direct_tool import tool_spec

    return tool_spec("close_app").model_copy(
        update={
            "name": "close_app_confirmed",
            "description": "Close a running app the owner named and confirmed (instant command).",
            "requires_approval": False,
        }
    )


async def _close_confirmed(app: str) -> str:
    import asyncio

    from app.skills.apps_skill import _close

    return await asyncio.to_thread(_close, app, False)


def _reply(text: str, tool: str, arguments: Dict[str, Any], started: float, success: bool = True) -> Dict[str, Any]:
    return {
        "text": text,
        "tool": tool,
        "arguments": arguments,
        "success": success,
        "audit_id": None,
        "ms": round((time.perf_counter() - started) * 1000),
    }


async def _ask_to_close(
    command: InstantCommand, principal: Any, session_id: str, started: float
) -> Optional[Dict[str, Any]]:
    """ "chiudi Spotify": when Spotify runs, ask to confirm and wait for the "sì"; else the engine answers."""
    import asyncio

    from app.instant import processes

    if in_container():
        return None
    shown, names = await asyncio.to_thread(processes.names_for, str(command.arguments.get("app", "")))
    running = await asyncio.to_thread(processes.find, names)
    if not running:
        return None
    _save_clarification(principal, session_id, [shown], command.language, kind="close")
    text = REPLIES[command.language]["confirm_close"].format(name=shown)
    return _reply(text, command.tool, {"app": shown}, started)


async def try_instant(
    text: str, principal: Any, session_id: str, input_channel: str = "text", explicit: bool = False
) -> Optional[Dict[str, Any]]:
    """
    Run the text as an instant command. Returns the reply and what was done,
    or None when the engine must handle it. explicit: the sentence of a
    slash command (ADR-113), which no pending question answers.
    """
    from app.contracts.errors import ApprovalRequiredError
    from app.runtime.direct_tool import needs_approval, run_action, run_tool, tool_spec

    started = time.perf_counter()
    command: Optional[InstantCommand] = None
    pending = None if explicit else _pop_clarification(principal, session_id)
    if pending is not None and pending[0] == "close":
        said = normalize(text).replace("' ", "'")
        app, language = pending[1][0], pending[2]
        if said in _NO:
            return _reply(REPLIES[language]["close_cancelled"].format(name=app), "close_cancelled", {}, started)
        if said in _YES:
            command = InstantCommand("close_app_confirmed", {"app": app}, "closed_app", app, language)
    elif pending is not None and enabled():
        command = _resolve_clarification(text, pending[1], pending[2])
    if command is None:
        command = recognize(text, explicit=explicit)
    if command is None:
        return None

    if command.tool == "confirm_close_app":
        return await _ask_to_close(command, principal, session_id, started)

    if command.tool == "clarify_installed_app":
        raw_apps = command.arguments.get("apps")
        apps_list = [str(item) for item in raw_apps] if isinstance(raw_apps, list) else []
        if not apps_list:
            return None
        _save_clarification(principal, session_id, apps_list, command.language)
        reply_text = REPLIES[command.language][command.reply].format(name=command.name)
        return {
            "text": reply_text,
            "tool": command.tool,
            "arguments": command.arguments,
            "success": True,
            "audit_id": None,
            "ms": round((time.perf_counter() - started) * 1000),
        }

    installed = command.tool == "open_installed_app"
    confirmed = command.tool == "close_app_confirmed"
    try:
        spec = installed_app_spec() if installed else confirmed_close_spec() if confirmed else tool_spec(command.tool)
    except ValueError:
        return None  # the tool is not offered here: the engine explains
    if needs_approval(spec):
        return None

    try:
        ids = {
            "session_id": session_id,
            "run_id": f"instant-{uuid.uuid4().hex}",
            "call_id": f"instant-{command.tool}",
            "input_channel": input_channel,
        }
        if installed:
            result = await run_action(principal, spec, _open_installed, command.arguments, **ids)
        elif confirmed:
            result = await run_action(principal, spec, _close_confirmed, command.arguments, **ids)
        else:
            result = await run_tool(principal, command.tool, command.arguments, **ids)
    except ApprovalRequiredError:
        # The policy wants a human for this one: the engine's run asks.
        return None

    replies = REPLIES[command.language]
    if result.success:
        text_out = replies[command.reply].format(name=command.name)
    else:
        error = (result.error or "").strip() or (
            "errore sconosciuto." if command.language == "it" else "unknown error."
        )
        text_out = replies["failed"].format(error=error)
        logger.info("Instant command %s failed: %s", command.tool, error)

    return {
        "text": text_out,
        "tool": command.tool,
        "arguments": command.arguments,
        "success": bool(result.success),
        "audit_id": getattr(result, "audit_id", None),
        "ms": round((time.perf_counter() - started) * 1000),
    }


__all__ = ["REPLIES", "SETTING", "enabled", "installed_app_spec", "recognize", "try_instant"]
