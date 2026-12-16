"""
@file backend/app/agent_engine/delegation_request.py
@description When the owner asks for subagents, Aurora uses them or says why not.

Delegation (F8, ADR-029) is the model's choice: `delegate_task` is one tool
among the others. When the owner's own request asks for agents ("usa gli
agenti per…", "split the work between subagents"), that choice is theirs:

- the run is shown `delegate_task` whatever the skill index picked;
- the worker is told to hand at least one self-contained part to a
  subagent;
- if the run ends without starting one, the answer says so, and why:
  delegation turned off in the settings, the call refused (the run's limit
  or budget), or the model did all the work itself.

Only the original request is matched, as in app_access.py: never files,
memories or what a tool returned. A subagent's task never counts: a
subagent cannot delegate again.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

from app.agent_engine.delegation import DELEGATE_TOOL

# The agents themselves: agente/agenti, sub-agente, sottoagenti, agents,
# sub-agents. "agenda" or "agenzia" are other words, and so are the people
# called agents (an estate agent, a travel agent...) and a browser's user agent.
_PEOPLE = (
    r"(?!\W+(?:immobiliar|assicurativ|di (?:viaggio|commercio|polizia|borsa)|segret|di cambio|"
    r"della|del|real estate|insurance|travel|of))"
)
_AGENTS = rf"(?<!user )(?:sub[- ]?|sotto[- ]?)?agent(?:e|i|s)?\b{_PEOPLE}"
# A request for them: a verb of use or delegation, or "with/through" agents.
_USE = (
    r"(?:usa|usare|uso|utilizza|utilizzare|impiega|avvia|lancia|crea|attiva|affida|delega|"
    r"dividi|distribuisci|fai lavorare|fallo fare|con|tramite|attraverso|tra|fra|più|piu|"
    r"use|using|spawn|start|launch|run|delegate|hand off|split|divide|with|through|between|multiple|several)"
)
_ASKS = re.compile(rf"\b{_USE}\b(?:\W+\w+){{0,3}}?\W+{_AGENTS}", re.IGNORECASE)
_NEGATED = re.compile(
    rf"\b(?:non|senza|niente|nessun[oa]?|don['’]t|do not|without|no)\b(?:\W+\w+){{0,3}}?\W+{_AGENTS}",
    re.IGNORECASE,
)

WORKER_INSTRUCTION = (
    "The owner explicitly asked you to use subagents for this request. Hand at least one "
    "self-contained part of the work to a subagent with delegate_task (one call per part), "
    "then put their results together. If delegate_task is refused, finish the work yourself "
    "and say in your answer that the subagents could not be used, and why."
)


def asks_for_subagents(text: str) -> bool:
    """True when the owner's request asks for agents to do the work."""
    text = text or ""
    return bool(_ASKS.search(text)) and not _NEGATED.search(text)


def with_delegation(
    exposed: list[str] | None, registered: Iterable[str], *, requested: bool
) -> list[str] | None:
    """The tools of the run, with delegate_task when the owner asked for it."""
    if not requested or exposed is None:
        return exposed
    available = list(registered)
    if DELEGATE_TOOL not in available or DELEGATE_TOOL in exposed:
        return exposed
    return [tool for tool in available if tool in set(exposed) | {DELEGATE_TOOL}]


def missing_delegation_reason(
    context: Mapping[str, Any], usage: Mapping[str, Any], *, max_subagents: int
) -> str | None:
    """
    Why a run the owner asked to delegate started no subagent; None when it
    started one, or was not asked to.
    """
    if not context.get("subagents_requested"):
        return None
    if int(usage.get("subagents") or 0) > 0:
        return None
    if max_subagents <= 0:
        return "off"
    if DELEGATE_TOOL in (context.get("tools_used") or []):
        return "refused"
    return "not_used"


_NOTICE = {
    "it": {
        "off": "Non ho usato sotto-agenti: la delega è spenta nelle impostazioni "
        "(«Subagents per run» è 0).",
        "refused": "Non ho potuto usare sotto-agenti: la richiesta è stata rifiutata "
        "(limite di sotto-agenti o budget della run esauriti), quindi ho fatto tutto io.",
        "not_used": "Non ho usato sotto-agenti, anche se li avevi chiesti: ho svolto il "
        "lavoro da sola. Riprova chiedendo di dividere il compito in parti.",
    },
    "en": {
        "off": "I did not use subagents: delegation is turned off in the settings "
        "(«Subagents per run» is 0).",
        "refused": "I could not use subagents: the request was refused (the run's subagent "
        "limit or budget was used up), so I did all the work myself.",
        "not_used": "I did not use subagents, although you asked for them: I did the work "
        "myself. Try again asking to split the task into parts.",
    },
}


def notice(reason: str, language: str) -> str:
    return _NOTICE.get(language, _NOTICE["en"])[reason]


def with_delegation_notice(
    answer: str,
    context: Mapping[str, Any],
    usage: Mapping[str, Any],
    *,
    max_subagents: int,
    language: str,
) -> str:
    """The accepted answer, with the line that says why no subagent was used."""
    reason = missing_delegation_reason(context, usage, max_subagents=max_subagents)
    if reason is None:
        return answer
    return f"{answer.rstrip()}\n\n_{notice(reason, language)}_"
