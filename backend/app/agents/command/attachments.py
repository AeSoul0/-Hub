"""
@file backend/app/agents/command/attachments.py
@description Reads bounded conversation uploads as image data or document
text. Attachments belong to the run and are not indexed in the working folder.
"""

from __future__ import annotations

import asyncio
import base64
from pathlib import PurePosixPath

from fastapi import HTTPException, UploadFile

from app.contracts.attachments import Attachment
from app.documents.index import SUPPORTED_SUFFIXES, extract_chunks

MAX_FILES = 4
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_TOTAL_BYTES = 10 * 1024 * 1024
MAX_TEXT_CHARS = 12_000
_IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
_TEXT_SUFFIXES = SUPPORTED_SUFFIXES | {".csv", ".tsv", ".json", ".log"}


def _image_matches(media_type: str, data: bytes) -> bool:
    if media_type == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if media_type == "image/jpeg":
        return data.startswith(b"\xff\xd8\xff")
    return data.startswith(b"RIFF") and data[8:12] == b"WEBP"


def _document_text(name: str, data: bytes) -> str:
    parts: list[str] = []
    length = 0
    for locator, text in extract_chunks(name, data):
        part = f"[{locator}] {text}"
        parts.append(part)
        length += len(part) + 1
        if length > MAX_TEXT_CHARS:
            return "\n".join(parts)[:MAX_TEXT_CHARS] + "\n[Attachment text shortened]"
    return "\n".join(parts)


async def read_attachments(uploads: list[UploadFile]) -> list[Attachment]:
    if len(uploads) > MAX_FILES:
        raise HTTPException(422, f"Attach up to {MAX_FILES} files per message.")

    attachments: list[Attachment] = []
    remaining = MAX_TOTAL_BYTES
    for upload in uploads:
        name = PurePosixPath((upload.filename or "").replace("\\", "/")).name
        if not name or len(name) > 160 or not name.isprintable():
            raise HTTPException(422, "An attachment has an invalid filename.")
        suffix = PurePosixPath(name).suffix.lower()
        media_type = _IMAGE_TYPES.get(suffix)
        if not media_type and suffix not in _TEXT_SUFFIXES:
            raise HTTPException(422, f"Unsupported attachment type for {name}.")

        limit = min(MAX_FILE_BYTES, remaining)
        data = await upload.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(413, "Attachments can be up to 5 MB each and 10 MB in total.")
        if not data:
            raise HTTPException(422, f"The attachment {name} is empty.")
        remaining -= len(data)

        if media_type:
            if not _image_matches(media_type, data):
                raise HTTPException(422, f"The attachment {name} is not a valid {media_type} image.")
            attachments.append({"name": name, "media_type": media_type, "data": base64.b64encode(data).decode("ascii")})
            continue

        try:
            text = await asyncio.to_thread(_document_text, name, data)
        except Exception as exc:  # noqa: BLE001 - malformed documents have several parser-specific errors
            raise HTTPException(422, f"ÆHub could not read the attachment {name}.") from exc
        if not text:
            raise HTTPException(422, f"No readable text was found in {name}.")
        attachments.append({"name": name, "media_type": "text/plain", "text": text})

    return attachments
