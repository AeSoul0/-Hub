"""
@file backend/app/agents/command/channels.py
@description How a command reaches the engine and how its answer comes
back: input channels, deliveries ("full" or "live"), outputs, the page's
command and conversation ids, and the slash commands.
"""

from __future__ import annotations

import re
from contextvars import ContextVar
from typing import Any

INPUT_CHANNELS = ("text", "voice")

# ==============================================================================
# SLASH COMMAND PROCESSING
# ==============================================================================


async def execute_slash_command(
    cmd: str,
    session_id: str,
) -> dict[str, Any]:
    """
    Execute a slash command. Only /stop exists: /clear, /precise, /creative,
    /deep and /fast wrote session settings nobody read, so they never had an
    effect and were removed with the legacy database module (M15). To stop a
    running agent, use Stop on the Runs page (the kill switch).
    """
    del session_id
    cmd = cmd.lower().strip()

    if cmd == "/stop":
        return {
            "transcription": (
                "[Sistema: Operazione interrotta. "
                "In attesa di istruzioni.]"
            ),
            "audio_base64": "",
        }

    return {
        "transcription": "Comando sconosciuto. Direttive accettate: stop.",
        "audio_base64": "",
    }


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
    "OUTPUTS",
    "command_id_of",
    "conversation_session",
    "execute_slash_command",
]
