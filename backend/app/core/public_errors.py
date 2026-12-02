"""
@file backend/app/core/public_errors.py
@description What an unexpected failure says to the client (Z5, ADR-058).

A route that catches every exception used to answer with its text, so a
database error showed the database host and port, and a library error could
show anything it carries. The engine's own errors are written for the user
and stay; any other exception goes to the backend log, and the client reads
that the details are there.
"""

from __future__ import annotations

import logging

from app.agent_engine.errors import AgentEngineError
from app.agent_engine.routing import ProviderUnavailableError, RoutingConfigError

logger = logging.getLogger(__name__)

# The failures whose text is a message for the user.
PUBLIC = (AgentEngineError, ProviderUnavailableError, RoutingConfigError)

INTERNAL = "an internal error; the details are in the backend log."


def failure_detail(prefix: str, exc: BaseException) -> str:
    """'<prefix>: <reason>', with the reason kept only when it is public."""
    if isinstance(exc, PUBLIC):
        return f"{prefix}: {exc}"
    logger.error("%s: %s", prefix, exc, exc_info=exc)
    return f"{prefix}: {INTERNAL}"


__all__ = ["INTERNAL", "PUBLIC", "failure_detail"]
