"""
@file backend/app/agent_engine/classes.py
@description What kind of request a command is, before and after the model
(Z1-B, ADR-081). A leaf of the engine: it reads the roles of the routing and
nothing that runs a model, so the clock (timings) and the runtime both use
it without importing each other.

- SIMPLE_ROLES: the roles of short plain requests (triage) and quick jobs
  (fast worker); their answer can skip the Critic.
- READ_ONLY_TOOLS: tools that only read; a simple request answered with
  these (or none) still skips it.
- command_guess(): "simple" or "long" from the role the triage picks by the
  text alone, shown by the Nucleo as soon as the command arrives.
"""

from __future__ import annotations

from typing import Optional

from app.agent_engine.routing import triage_role
from app.llm_config.routing import Role

SIMPLE_ROLES = frozenset({Role.TRIAGE.value, Role.FAST_WORKER.value})
READ_ONLY_TOOLS = frozenset({"search_documents"})

# What a command looks like when it arrives, before any model call:
# "simple" for the roles of short requests, "long" for the others.
GUESSES = ("simple", "long")


def command_guess(task: str, role: Optional[str] = None) -> str:
    """The guess from the role the triage picks by the text alone (no model call)."""
    try:
        picked = triage_role(task, role).value
    except ValueError:
        return "long"
    return "simple" if picked in SIMPLE_ROLES else "long"


__all__ = ["GUESSES", "READ_ONLY_TOOLS", "SIMPLE_ROLES", "command_guess"]
