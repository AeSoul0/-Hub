"""
@file backend/app/agents/command/retry.py
@description Resolves an explicit request to retry the caller's latest run.
Only instructions from the authenticated conversation can start a replay.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.exc import SQLAlchemyError

from app.agent_engine.routing import command_role
from app.agent_engine.state.recent import RecentRun, latest_run
from app.contracts.models import AgentRunStatus
from app.contracts.recovery import RecoveryMode
from app.core.security import Principal
from app.instant.matcher import normalize

_COMMANDS = {
    "retry": "en",
    "retry last run": "en",
    "retry the last run": "en",
    "riprova": "it",
    "riprova l ultima run": "it",
    "riprova l ultima esecuzione": "it",
}
_ANALYZE = {
    "analyze the error": "en",
    "analyse the error": "en",
    "diagnose the error": "en",
    "analyze the last error": "en",
    "analizza l errore": "it",
    "analizza l ultimo errore": "it",
}
_REPAIR = {
    "analyze the error and fix it": "en",
    "analyse the error and fix it": "en",
    "fix the error": "en",
    "fix the last error": "en",
    "retry and fix the error": "en",
    "analizza l errore e correggilo": "it",
    "analizza l errore e risolvilo": "it",
    "analizza l errore e correggi": "it",
    "correggi l errore": "it",
    "riprova e correggi l errore": "it",
    "analizza e correggi l errore": "it",
    "riprova e risolvi l errore": "it",
}
_REPLIES = {
    "en": {
        "busy": "A retry is already in progress.",
        "completed": "The latest run already completed.",
        "active": "The latest run is still in progress. You can follow it in Runs.",
        "missing": "There is no saved task to retry.",
        "no_failure": "There is no failed run to investigate.",
        "unavailable": "Run history is currently unavailable. Try again when ÆHub reconnects to its database.",
    },
    "it": {
        "busy": "C'è già un nuovo tentativo in corso.",
        "completed": "L'ultima esecuzione è già terminata con successo.",
        "active": "L'ultima esecuzione è ancora in corso. Puoi seguirla nella pagina delle esecuzioni.",
        "missing": "Non c'è un compito salvato da riprovare.",
        "no_failure": "Non c'è un'esecuzione fallita da analizzare.",
        "unavailable": "Lo storico non è disponibile. Riprova quando ÆHub si riconnette al database.",
    },
}
_RETRYABLE = {AgentRunStatus.FAILED, AgentRunStatus.CANCELLED, AgentRunStatus.EXPIRED}
_active: set[tuple[str, str]] = set()


def recovery_command(text: str) -> tuple[str, RecoveryMode] | None:
    sentence = normalize(text).replace("' ", " ")
    if language := _COMMANDS.get(sentence):
        return language, "retry"
    if language := _ANALYZE.get(sentence):
        return language, "analyze"
    if language := _REPAIR.get(sentence):
        return language, "repair"
    return None


def saved_role(run: RecentRun) -> str | None:
    try:
        role = command_role(run.role)
    except ValueError:
        return None
    return role.value if role else None


@asynccontextmanager
async def retry_latest(
    principal: Principal, language: str, mode: RecoveryMode = "retry"
) -> AsyncIterator[RecentRun | str]:
    """Hold the desktop backend's retry slot until the command ends."""
    messages = _REPLIES[language]
    key = (principal.workspace_id, principal.id)
    if key in _active:
        yield messages["busy"]
        return

    _active.add(key)
    try:
        try:
            previous = latest_run(
                principal.id, principal.workspace_id, recovery=True, failed_only=mode != "retry"
            )
        except SQLAlchemyError:
            yield messages["unavailable"]
            return

        if previous is None:
            yield messages["missing" if mode == "retry" else "no_failure"]
        elif previous.status is AgentRunStatus.COMPLETED:
            yield messages["completed"]
        elif previous.status not in _RETRYABLE:
            yield messages["active"]
        elif mode != "analyze" and (not previous.description or not previous.description.strip()):
            yield messages["missing"]
        else:
            yield previous
    finally:
        _active.remove(key)
