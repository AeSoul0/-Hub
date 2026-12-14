"""
@file backend/app/contracts/attachments.py
@description The serializable attachments of a conversation command. A run
keeps extracted document text or base64 image data so it can be resumed.
"""

from __future__ import annotations

from typing import NotRequired, TypedDict


class Attachment(TypedDict):
    name: str
    media_type: str
    text: NotRequired[str]
    data: NotRequired[str]
