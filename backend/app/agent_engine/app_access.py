"""
@file backend/app/agent_engine/app_access.py
@description Scope Control Plane access to the authenticated task text.
Only the original request is matched, before files, memories or model replies.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

_RUN = re.compile(
    r"\b(?:(?:last|previous|latest|active|current) (?:run|execution)|checker (?:failed|failure|error)|"
    r"(?:ultim[ao]|precedente) (?:run|esecuzione)|errore (?:del )?(?:critic[oa]|checker))\b"
)
_ACTIVITY = re.compile(
    r"\b(?:app status|(?:æhub|aehub) status|what is happening|what (?:is|are) .*doing|stato di (?:æhub|aehub)|"
    r"cosa sta (?:succedendo|facendo))\b"
)
_VOICE = re.compile(r"\b(?:piper|lessac|voice settings|(?:my|current|selected|english) voice|voce|voci)\b")
_APP = re.compile(
    r"\b(?:æhub|aehub|the app|l'app|control plane|settings|impostazioni|interfaccia|"
    r"speech recognition|model effort|wake word|microphone)\b"
)
_REQUEST = re.compile(
    r"\b(?:what|which|how|check|show|see|read|tell|inspect|is|works|qual[ei]|come|controlla|vedi|mostra|stato)\b"
)
_CHANGE = re.compile(
    r"\b(?:set|select|use|enable|disable|turn|change|switch|configure|install|update|lower|raise|"
    r"metti|imposta|usa|seleziona|attiva|disattiva|cambia|configura|installa|riduci|aumenta)\b"
)
APP_ACCESS_TOOLS = frozenset({
    "get_app_state", "get_voice_settings", "set_app_setting", "set_interface_language",
    "set_voice_language_warning", "set_piper_voice",
})


def wants_run_status(text: str) -> bool:
    text = text.lower()
    return bool(_RUN.search(text) or (_APP.search(text) and _ACTIVITY.search(text)))


def scope_app_tools(
    text: str, selected: list[str] | None, registered: Iterable[str], *, subagent: bool,
) -> list[str] | None:
    """Apply the request grant to both model exposure and Gateway authorization."""
    available = list(registered)
    if APP_ACCESS_TOOLS.isdisjoint(available):
        return selected

    text = text.lower()
    granted: set[str] = set()
    if not subagent:
        if _VOICE.search(text) and (_REQUEST.search(text) or _CHANGE.search(text)):
            granted.add("get_voice_settings")
            if _CHANGE.search(text):
                granted.add("set_piper_voice")
        if _APP.search(text) and (_REQUEST.search(text) or _CHANGE.search(text)):
            granted.add("get_app_state")
            if _CHANGE.search(text):
                granted.update({"set_app_setting", "set_interface_language", "set_voice_language_warning"})

    original = set(available if selected is None else selected)
    allowed = (original - APP_ACCESS_TOOLS) | granted
    return [tool for tool in available if tool in allowed]
