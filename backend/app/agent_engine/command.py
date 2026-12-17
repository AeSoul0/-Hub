"""
@file backend/app/agent_engine/command.py
@description One command for the engine and what the engine answers (PR 2 of
the architecture plan): typed fields in place of the message dictionary
shaped like LangGraph's state ("messages", "configurable", "recursion_limit")
that the engine used to take.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Optional, Sequence

from app.contracts.attachments import Attachment
from app.contracts.recovery import RecoveryContext
from app.core.principal import Principal


@dataclass(frozen=True)
class Command:
    """
    What the owner asked, for whom and how. `role` and `model` are the ones
    chosen for this command (F8, roadmap point 6): None leaves them to the
    triage and to the role's chain. A retry (`retry_of`) gets a new run id.
    """

    text: str
    session_id: str
    principal: Principal
    input_channel: Literal["text", "voice"] = "text"
    role: Optional[str] = None
    model: Optional[str] = None
    attachments: Optional[Sequence[Attachment]] = None
    retry_of: Optional[str] = None
    recovery: Optional[RecoveryContext] = None
    run_id: Optional[str] = None


@dataclass(frozen=True)
class EngineResult:
    """
    The run's outcome: its answer, or its state when it parked on an
    approval or was stopped (respond.py turns those into one short line).
    """

    result: Any
    run_id: Optional[str] = None

    @property
    def text(self) -> str:
        return "" if self.result is None else str(self.result)


__all__ = ["Command", "EngineResult"]
