"""
@file backend/app/agents/command/speech.py
@description The spoken side of a reply: text cleaned of formatting for
the speech engine, and the audio of a reply when this side speaks it.
"""

from __future__ import annotations

import re

from app.agents.command.channels import _live
from app.voice.links import URL
from app.voice.pipeline import speak

# [label](address), the address kept for the conversation.
_MARKDOWN_LINK = re.compile(
    r"\[([^\]]*)\]\(\s*<?((?:https?|ftp)://[^)\s>]+|mailto:[^)\s>]+)>?\s*\)", re.IGNORECASE
)


def _clean_words(text: str) -> str:
    """Formatting characters out of plain words (never out of an address)."""
    text = re.sub(r"\\", "", text)
    return (
        text.replace("*", "")
        .replace("#", "")
        .replace("_", "")
        .replace("[", "")
        .replace("]", "")
        .replace("`", "")
    )


def clean_text_for_speech(
    text: str,
) -> str:
    """
    Remove formatting characters and normalize whitespace for TTS output.

    This is also the line the conversation shows, so links stay there whole
    and clickable: a Markdown link becomes "label (address)", and an address
    keeps its _, # and the rest. The voice never says them (app.voice.links).
    """
    if not text:
        return ""

    text = _MARKDOWN_LINK.sub(
        lambda match: (
            f"{match.group(1).strip()} ({match.group(2)})"
            if match.group(1).strip() and match.group(1).strip() != match.group(2)
            else match.group(2)
        ),
        text,
    )
    pieces = []
    last = 0
    for match in URL.finditer(text):
        address = match.group(0).rstrip(".,;:!?…»”’")
        pieces.append(_clean_words(text[last : match.start()]))
        pieces.append(address)
        last = match.start() + len(address)
    pieces.append(_clean_words(text[last:]))
    text = "".join(pieces)

    # A line break is a pause: a full stop where the line has none, and
    # never two (a paragraph's "Done.\n\nNext" is "Done. Next").
    text = re.sub(
        r"([.!?…:;])?[ \t]*\n+\s*",
        lambda match: (match.group(1) or ".") + " ",
        text,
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
