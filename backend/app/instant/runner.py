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
from typing import Any, Dict, List, Optional, Tuple

from app.core.runtime_config import config_value
from app.instant import installed_apps
from app.instant.apps import configured_apps, in_container
from app.instant.matcher import InstantCommand, match

logger = logging.getLogger(__name__)

SETTING = "AEHUB_INSTANT_COMMANDS"

REPLIES: Dict[str, Dict[str, str]] = {
    "it": {
        "open_app": "Apro {name}.",
        "open_folder": "Apro la cartella {name}.",
        "light_on": "{name}: luce accesa.",
        "light_off": "{name}: luce spenta.",
        "locked": "{name}: chiusa a chiave.",
        "volume_up": "Alzo il volume.",
        "volume_down": "Abbasso il volume.",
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
        "failed": "Non ci sono riuscita: {error}",
    },
    "en": {
        "open_app": "Opening {name}.",
        "open_folder": "Opening the {name} folder.",
        "light_on": "{name}: light on.",
        "light_off": "{name}: light off.",
        "locked": "{name}: locked.",
        "volume_up": "Volume up.",
        "volume_down": "Volume down.",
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


def _installed_name(words: str) -> Optional[str]:
    app = installed_apps.find(words)
    return app.name if app else None


def recognize(text: str) -> Optional[InstantCommand]:
    """The instant command the text is, against what the user declared, or None."""
    if not enabled():
        return None
    lights, locks = _home_devices()
    installed = None if in_container() else _installed_name
    return match(text, apps=configured_apps(), lights=lights, locks=locks, installed=installed)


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


async def try_instant(
    text: str,
    principal: Any,
    session_id: str,
    input_channel: str = "text",
) -> Optional[Dict[str, Any]]:
    """
    Run the text as an instant command. Returns the reply and what was done,
    or None when the engine must handle it.
    """
    from app.contracts.errors import ApprovalRequiredError
    from app.runtime.direct_tool import needs_approval, run_action, run_tool, tool_spec

    started = time.perf_counter()
    command = recognize(text)
    if command is None:
        return None

    installed = command.tool == "open_installed_app"
    try:
        spec = installed_app_spec() if installed else tool_spec(command.tool)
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
        else:
            result = await run_tool(principal, command.tool, command.arguments, **ids)
    except ApprovalRequiredError:
        # The policy wants a human for this one: the engine's run asks.
        return None

    replies = REPLIES[command.language]
    if result.success:
        text_out = replies[command.reply].format(name=command.name)
    else:
        error = (result.error or "").strip() or ("errore sconosciuto." if command.language == "it" else "unknown error.")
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
