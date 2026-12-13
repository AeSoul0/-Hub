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
from app.core.security import Principal
from app.instant.matcher import normalize

_COMMANDS = {
    "retry": "en",
    "retry last run": "en",
    "retry the last run": "en",
    "riprova": "it",
    "riprova l' ultima run": "it",
    "riprova l' ultima esecuzione": "it",
}
_REPLIES = {
    "en": {
        "busy": "A retry is already in progress.",
        "completed": "The latest run already completed.",
        "active": "The latest run is still in progress. You can follow it in Runs.",
        "missing": "There is no saved task to retry.",
        "unavailable": "Run history is currently unavailable. Try again when ÆHub reconnects to its database.",
    },
    "it": {
        "busy": "C'è già un nuovo tentativo in corso.",
        "completed": "L'ultima esecuzione è già terminata con successo.",
        "active": "L'ultima esecuzione è ancora in corso. Puoi seguirla nella pagina delle esecuzioni.",
        "missing": "Non c'è un compito salvato da riprovare.",
        "unavailable": "Lo storico non è disponibile. Riprova quando ÆHub si riconnette al database.",
    },
}
_RETRYABLE = {AgentRunStatus.FAILED, AgentRunStatus.CANCELLED, AgentRunStatus.EXPIRED}
_active: set[tuple[str, str]] = set()


def retry_language(text: str) -> str | None:
    return _COMMANDS.get(normalize(text))


def saved_role(run: RecentRun) -> str | None:
    try:
        role = command_role(run.role)
    except ValueError:
        return None
    return role.value if role else None


@asynccontextmanager
async def retry_latest(principal: Principal, language: str) -> AsyncIterator[RecentRun | str]:
    """Hold the desktop backend's retry slot until the command ends."""
    messages = _REPLIES[language]
    key = (principal.workspace_id, principal.id)
    if key in _active:
        yield messages["busy"]
        return

    _active.add(key)
    try:
        try:
            previous = latest_run(principal.id, principal.workspace_id)
        except SQLAlchemyError:
            yield messages["unavailable"]
            return

        if previous is None:
            yield messages["missing"]
        elif previous.status is AgentRunStatus.COMPLETED:
            yield messages["completed"]
        elif previous.status not in _RETRYABLE:
            yield messages["active"]
        elif not previous.description or not previous.description.strip():
            yield messages["missing"]
        else:
            yield previous
    finally:
        _active.remove(key)
