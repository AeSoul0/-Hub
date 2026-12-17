"""
@file backend/app/agent_engine/app_access.py
@description Scope Control Plane access and selected actions to the authenticated task text.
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
    r"speech recognition|model effort|wake word|microphone|attachments?|allegat[oi]|upload limits|limiti di caricamento|"
    r"file caricabili|numero massimo di file|max(?:imum)? (?:number of files|file size))\b"
)
_REQUEST = re.compile(
    r"\b(?:what|which|how|check|show|see|read|tell|inspect|is|works|qual[ei]|come|controlla|vedi|mostra|stato)\b"
)
_CHANGE = re.compile(
    r"\b(?:set|select|use|enable|disable|turn|change|switch|configure|install|update|lower|raise|"
    r"metti|imposta|usa|seleziona|attiva|disattiva|cambia|configura|installa|riduci|aumenta|abbassa|porta)\b"
)
APP_ACCESS_TOOLS = frozenset(
    {
        "get_app_state",
        "get_voice_settings",
        "set_app_setting",
        "set_interface_language",
        "set_voice_language_warning",
        "set_piper_voice",
    }
)
# save_draft copies a draft onto the computer: only on a clear request too (ADR-112).
_FILE_CREATE_TOOLS = frozenset({"write_file", "make_folder", "save_draft"})
_FILE_EDIT_TOOLS = frozenset({"replace_file"})
_POMODORO_TOOLS = frozenset({"start_pomodoro"})
_FILE_TARGET = re.compile(
    r"\b(?:files?|folders?|documents?|reports?|spreadsheets?|readme|csv|json|markdown|"
    r"cartell[ae]|document[oi]|report|resocont[oi]|relazion[ei]|fogli[oi])\b|[\w-]\.[a-z0-9]{1,8}\b"
)
_FILE_PATH = re.compile(r"[\w./\\-]+\.[a-z0-9]{1,8}\b")
_FILE_CREATE = r"(?:create|make|write|save|export|generate|copy|add|crea|scrivi|salva|esporta|genera|copia|aggiungi)"
_FILE_EDIT = (
    r"(?:edit|modify|update|append|overwrite|replace|write|add|modifica|aggiorna|sovrascrivi|sostituisci|aggiungi)"
)
_INSTRUCTIONS_ONLY = re.compile(
    r"^(?:(?:tell me |explain )?how (?:to|do i|can i)|what happens|come (?:si|posso|faccio)|spiegami come)\b"
)
_START_POMODORO = r"(?:start|begin|set|run|create|crea|avvia|imposta|inizia|avviare|metti|fai partire)"


def wants_run_status(text: str) -> bool:
    text = text.lower()
    return bool(_RUN.search(text) or (_APP.search(text) and _ACTIVITY.search(text)))


def _asks_for(text: str, verbs: str) -> bool:
    requested = re.search(rf"\b{verbs}\b", text)
    negated = re.search(rf"\b(?:do not|don['’]t|never|non)\s+{verbs}\b", text)
    return bool(requested and not negated)


def scope_app_tools(
    text: str, selected: list[str] | None, registered: Iterable[str], *, subagent: bool, file_writes: bool = False
) -> list[str] | None:
    """Apply the request grant to both model exposure and Gateway authorization."""
    available = list(registered)
    scoped = APP_ACCESS_TOOLS | _POMODORO_TOOLS
    if file_writes:
        scoped |= _FILE_CREATE_TOOLS | _FILE_EDIT_TOOLS
    if scoped.isdisjoint(available):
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
        if not _INSTRUCTIONS_ONLY.search(text):
            if re.search(r"\bpomodoro\b", text) and (
                _asks_for(text, _START_POMODORO) or text in {"pomodoro", "pomodoro timer", "timer pomodoro"}
            ):
                granted.update(_POMODORO_TOOLS)
            if file_writes and _FILE_TARGET.search(text):
                action = _FILE_PATH.sub(" ", text)
                if _asks_for(action, _FILE_CREATE):
                    granted.update(_FILE_CREATE_TOOLS)
                if _asks_for(action, _FILE_EDIT):
                    granted.update(_FILE_EDIT_TOOLS)

    original = set(available if selected is None else selected)
    allowed = (original - scoped) | granted
    return [tool for tool in available if tool in allowed]
