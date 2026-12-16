"""
@file backend/app/voice/links.py
@description Links are never read aloud (1.0.3).

A link said by the voice is noise ("acca ti ti pi esse due punti barra
barra..."): the spoken answer leaves it out, and the written conversation
keeps it, clickable. A Markdown link keeps its label (`[the guide](url)`
says "the guide"); a bare address (https://..., www....) goes, with the
brackets or quotes around it.
"""

from __future__ import annotations

import re
from typing import List

# A web address: http(s), ftp, mailto, or one that starts with www.
URL = re.compile(
    r"(?:\b(?:https?|ftp)://|\bmailto:|\bwww\.)[^\s<>\"'\[\]{}()]+(?:\([^\s()]*\)[^\s<>\"'\[\]{}()]*)*",
    re.IGNORECASE,
)
# Punctuation that ends the sentence, not the address.
_TRAILING = ".,;:!?…»”’"
# [label](address) and [label](<address>).
_MARKDOWN = re.compile(r"!?\[([^\]]*)\]\(\s*<?[^)\s>]*>?(?:\s+\"[^\"]*\")?\s*\)")
# <https://...> autolinks.
_ANGLE = re.compile(r"<\s*((?:https?|ftp)://[^>\s]*|mailto:[^>\s]*)\s*>", re.IGNORECASE)


def find_links(text: str) -> List[str]:
    """The addresses in the text, without the punctuation after them."""
    return [match.group(0).rstrip(_TRAILING) for match in URL.finditer(text or "")]


def without_links(text: str) -> str:
    """The text to say: labels of Markdown links kept, every address gone."""
    if not text:
        return ""
    spoken = _MARKDOWN.sub(lambda match: match.group(1), text)
    spoken = _ANGLE.sub(" ", spoken)

    def drop(match: re.Match[str]) -> str:
        address = match.group(0)
        kept = address[len(address.rstrip(_TRAILING)) :]
        return kept

    spoken = URL.sub(drop, spoken)
    # What was around the address: "()", "( )", "<>", ":" left alone at the end.
    spoken = re.sub(r"\(\s*\)|\[\s*\]|<\s*>|\"\s*\"|«\s*»", " ", spoken)
    spoken = re.sub(r"[ \t]+", " ", spoken)
    spoken = re.sub(r"[ \t]+([.,;:!?…])", r"\1", spoken)
    # "Look here: ." -> "Look here." ; a colon or comma that now leads nowhere.
    spoken = re.sub(r"[:,]\s*([.!?…])", r"\1", spoken)
    spoken = re.sub(r"[:,]\s*$", "", spoken.strip())
    # A sentence that was only an address leaves its mark alone.
    spoken = re.sub(r"(^|[.!?…]\s*)[.,;:]+(?=\s|$)", r"\1", spoken)
    # Lines stay lines: a list is still a list for readable_aloud.
    return "\n".join(" ".join(line.split()) for line in spoken.splitlines() if line.strip()).strip()


__all__ = ["URL", "find_links", "without_links"]
