"""
@file backend/app/agents/command/speech.py
@description The spoken side of a reply: text cleaned of formatting for
the speech engine, and the audio of a reply when this side speaks it.
"""

from __future__ import annotations

import re

from app.agents.command.channels import _live
from app.voice.pipeline import speak


def clean_text_for_speech(
    text: str,
) -> str:
    """
    Remove formatting characters and normalize whitespace for TTS output.
    """
    if not text:
        return ""

    text = re.sub(
        r"\\",
        "",
        text,
    )

    text = (
        text.replace("*", "")
        .replace("#", "")
        .replace("_", "")
        .replace("[", "")
        .replace("]", "")
        .replace("`", "")
    )

    text = text.replace(
        "\n",
        ". ",
    )

    return re.sub(
        r"\s+",
        " ",
        text,
    ).strip()


async def _voice(text: str) -> tuple[str, str]:
    """The reply spoken here, or nothing when the Nucleo speaks it sentence by sentence or the voice is off."""
    from app.agent_engine.reply.spoken import reply_by_voice

    if _live.get() or not reply_by_voice():
        return "", ""
    return await speak(text)


__all__ = ["clean_text_for_speech"]
