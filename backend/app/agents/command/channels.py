"""
@file backend/app/agents/command/channels.py
@description How a command reaches the engine and how its answer comes
back: input channels, deliveries ("full" or "live"), outputs, the page's
command and conversation ids. The slash commands are app.instant.slash
(ADR-113).
"""

from __future__ import annotations

import re
from contextvars import ContextVar

INPUT_CHANNELS = ("text", "voice")

# "live" delivery (N1, ADR-040): the Nucleo shows the draft while the model
# writes and speaks the accepted answer sentence by sentence itself, so the
# reply carries no audio.
DELIVERIES = ("full", "live")
_live: ContextVar[bool] = ContextVar("aehub_live_delivery", default=False)
# The Nucleo's id of a live command: its drafts and its end carry it, so
# commands sent one after another, still running together, are told apart.
_command: ContextVar[str] = ContextVar("aehub_command_id", default="")
_COMMAND_ID = re.compile(r"[A-Za-z0-9-]{1,64}")
# The model chosen in the Nucleo for this command, "provider:model" or ""
# (roadmap point 6): it answers first, the role's chain follows.
_model: ContextVar[str] = ContextVar("aehub_command_model", default="")
# Chat (one model call, no tools) or agent (the engine), chosen in the Nucleo
# for this command (architecture plan, PR 6). Agent until the Nucleo sends it.
MODES = ("chat", "agent")
_mode: ContextVar[str] = ContextVar("aehub_command_mode", default="agent")


def command_id_of(raw: str) -> str:
    """A command id from the page, or "" when it is not one."""
    return raw if _COMMAND_ID.fullmatch(raw or "") else ""


# N6: a conversation of the Nucleo is a session of its own, "<principal>~<id>";
# without an id the command goes on in the principal's own session, as before.
CONVERSATION_SEPARATOR = "~"


def conversation_session(principal_id: str, conversation: str) -> str:
    """The session of a conversation the page started, or the principal's own."""
    conversation = command_id_of(conversation)
    return f"{principal_id}{CONVERSATION_SEPARATOR}{conversation}" if conversation else principal_id


# How the answer reaches the user (ADR-087): aloud and written, or written
# only (the Nucleo's voice switch is off).
OUTPUTS = ("voice", "text")


__all__ = [
    "CONVERSATION_SEPARATOR",
    "DELIVERIES",
    "INPUT_CHANNELS",
    "MODES",
    "OUTPUTS",
    "command_id_of",
    "conversation_session",
]
