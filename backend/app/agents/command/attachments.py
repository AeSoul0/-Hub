"""
@file backend/app/agents/command/attachments.py
@description Reads uploads, selected indexed documents and files chosen in
the Nucleo's own picker (inside the allowed folders) into bounded image or
text attachments for a conversation.
"""

from __future__ import annotations

import asyncio
import base64
from collections.abc import AsyncIterator, Iterable, Sequence
from pathlib import Path, PurePosixPath

from fastapi import HTTPException, UploadFile

from app.contracts.attachments import Attachment
from app.core.attachment_limits import MEGABYTE, attachment_limits
from app.core.guardrails import GuardrailException, validate_path
from app.core.security import ROLE_PERMISSIONS, Permission, Principal
from app.documents.index import SUPPORTED_SUFFIXES, DocumentIndex, extract_chunks

MAX_TEXT_CHARS = 12_000
_IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}
_TEXT_SUFFIXES = SUPPORTED_SUFFIXES | {".csv", ".tsv", ".json", ".log"}


def _image_matches(media_type: str, data: bytes) -> bool:
    if media_type == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if media_type == "image/jpeg":
        return data.startswith(b"\xff\xd8\xff")
    return data.startswith(b"RIFF") and data[8:12] == b"WEBP"


def _document_text(name: str, data: bytes) -> str:
    return _format_parts(extract_chunks(name, data))


def _format_parts(chunks: Iterable[tuple[str, str]]) -> str:
    parts: list[str] = []
    length = 0
    for locator, text in chunks:
        part = f"[{locator}] {text}"
        parts.append(part)
        length += len(part) + 1
        if length > MAX_TEXT_CHARS:
            return "\n".join(parts)[:MAX_TEXT_CHARS] + "\n[Attachment text shortened]"
    return "\n".join(parts)


def _disk_file(raw_path: str, limit: int) -> tuple[str, bytes]:
    """A file chosen in the Nucleo's picker: inside the allowed folders, read up to limit + 1 bytes."""
    try:
        path = validate_path(raw_path)
    except GuardrailException as exc:
        raise HTTPException(403, str(exc)) from exc
    if not path.is_file():
        raise HTTPException(404, "This file does not exist.")
    _check_name(path.name)
    with Path(path).open("rb") as handle:
        return path.name, handle.read(limit + 1)


def _check_name(name: str) -> None:
    if not name or len(name) > 160 or not name.isprintable():
        raise HTTPException(422, "An attachment has an invalid filename.")
    suffix = PurePosixPath(name).suffix.lower()
    if suffix not in _IMAGE_TYPES and suffix not in _TEXT_SUFFIXES:
        raise HTTPException(422, f"Unsupported attachment type for {name}.")


async def read_attachments(
    uploads: list[UploadFile],
    document_paths: Sequence[str] = (),
    principal: Principal | None = None,
    file_paths: Sequence[str] = (),
) -> list[Attachment]:
    limits = attachment_limits()
    if len(uploads) + len(document_paths) + len(file_paths) > limits["max_files"]:
        raise HTTPException(422, f"Attach up to {limits['max_files']} files per message.")

    attachments: list[Attachment] = []
    max_file_mb, max_total_mb = limits["max_file_mb"], limits["max_total_mb"]
    max_file_bytes = int(max_file_mb * MEGABYTE)
    remaining = int(max_total_mb * MEGABYTE)
    size_error = (
        f"Attachments can be up to {max_file_mb:g} MB each and {max_total_mb:g} MB in total."
    )

    if (document_paths or file_paths) and (
        principal is None
        or Permission.FILESYSTEM_ACCESS not in ROLE_PERMISSIONS.get(principal.role, [])
    ):
        raise HTTPException(403, "Reading the working folder needs file access.")

    if document_paths and principal is not None:
        index = DocumentIndex(principal.workspace_id)
        for path in document_paths:
            document = await asyncio.to_thread(index.attachment, path)
            if document is None:
                raise HTTPException(
                    status_code=404, detail="This file is not in the document index."
                )
            size, parts = document
            if size > min(max_file_bytes, remaining):
                raise HTTPException(413, size_error)
            remaining -= size
            attachments.append(
                {
                    "name": PurePosixPath(path).name,
                    "media_type": "text/plain",
                    "text": _format_parts(parts),
                }
            )

    # The name and the bytes (at most one past the limit) of uploads and picked files alike.
    async def contents() -> AsyncIterator[tuple[str, bytes]]:
        for upload in uploads:
            name = PurePosixPath((upload.filename or "").replace("\\", "/")).name
            limit = min(max_file_bytes, remaining)
            if upload.size is not None and upload.size > limit:
                raise HTTPException(413, size_error)
            yield name, await upload.read(limit + 1)
        for raw_path in file_paths:
            yield await asyncio.to_thread(_disk_file, raw_path, min(max_file_bytes, remaining))

    async for name, data in contents():
        _check_name(name)
        suffix = PurePosixPath(name).suffix.lower()
        media_type = _IMAGE_TYPES.get(suffix)
        limit = min(max_file_bytes, remaining)
        if len(data) > limit:
            raise HTTPException(413, size_error)
        if not data:
            raise HTTPException(422, f"The attachment {name} is empty.")
        remaining -= len(data)

        if media_type:
            if not _image_matches(media_type, data):
                raise HTTPException(
                    422, f"The attachment {name} is not a valid {media_type} image."
                )
            attachments.append(
                {
                    "name": name,
                    "media_type": media_type,
                    "data": base64.b64encode(data).decode("ascii"),
                }
            )
            continue

        try:
            text = await asyncio.to_thread(_document_text, name, data)
        except Exception as exc:  # noqa: BLE001 - malformed documents have several parser-specific errors
            raise HTTPException(422, f"ÆHub could not read the attachment {name}.") from exc
        if not text:
            raise HTTPException(422, f"No readable text was found in {name}.")
        attachments.append({"name": name, "media_type": "text/plain", "text": text})

    return attachments
