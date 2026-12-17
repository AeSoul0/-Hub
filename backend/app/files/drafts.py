"""
@file backend/app/files/drafts.py
@description The files a model makes, kept as drafts of their chat (roadmap
point 12, ADR-112).

A model never writes a new file onto the computer by itself any more. What
it makes goes into its chat's own drafts folder: `create_draft` writes text
there, and the files the sandboxed Python leaves in /tmp/out (Python without
Docker) are collected there. The owner sees each draft in the Nucleo with a
preview, and only **Save to computer** (or `save_draft`, which waits for
the owner's approval) copies it out.

- One folder per conversation, named by a hash of its session, under
  <data>/drafts (the data folder is one ÆHub protects: the files tools never
  reach it). Another chat's drafts are not reachable from a chat.
- Names are one file name, cleaned: no folder, no "..", no hidden name, no
  character Windows refuses, no reserved device name, at most 120 characters.
- Limits: 10 MB a draft, 100 drafts and 200 MB a chat. A draft with the same
  name is replaced (a model improving its own file); nothing outside the
  folder ever is.
- Only regular files count: a link, a folder, a device in the folder is
  ignored, never followed.
- Saving never replaces a file on the computer: "name (1).ext" instead.
"""

from __future__ import annotations

import contextvars
import hashlib
import mimetypes
import os
import re
import stat
import tempfile
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterator, List, Optional

MAX_DRAFT_BYTES = 10 * 1024 * 1024
MAX_DRAFTS = 100
MAX_CHAT_BYTES = 200 * 1024 * 1024
MAX_NAME_CHARS = 120
# What the preview shows of a text draft.
PREVIEW_BYTES = 200_000
# The sandbox's output folder as the code sees it (Python without Docker).
SANDBOX_OUT = "out"
MAX_COLLECTED = 20

TEXT_SUFFIXES = frozenset(
    {
        ".txt",
        ".md",
        ".markdown",
        ".csv",
        ".tsv",
        ".json",
        ".log",
        ".ini",
        ".cfg",
        ".toml",
        ".yaml",
        ".yml",
        ".xml",
        ".html",
        ".htm",
        ".css",
        ".py",
        ".js",
        ".ts",
        ".tsx",
        ".jsx",
        ".java",
        ".c",
        ".cpp",
        ".h",
        ".cs",
        ".go",
        ".rs",
        ".sql",
        ".sh",
        ".ps1",
        ".bat",
        ".svg",
        ".tex",
        ".rst",
        ".srt",
        ".vtt",
        ".ics",
        ".vcf",
    }
)
IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}
_RESERVED = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\..*)?$", re.IGNORECASE)
_REFUSED_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]')


class DraftError(ValueError):
    """A draft that cannot be made, read or saved; said to the user as it is."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Draft:
    name: str
    size: int
    modified: float
    kind: str  # "text", "image" or "file"
    mime: str


# The chat the running tool belongs to: set by the runtime around each tool call.
_session: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("aehub_draft_session", default=None)


def set_session(session_id: Optional[str]) -> contextvars.Token[Optional[str]]:
    return _session.set(session_id or None)


def reset_session(token: contextvars.Token[Optional[str]]) -> None:
    _session.reset(token)


def current_session() -> Optional[str]:
    return _session.get()


def root() -> Path:
    """Where every chat's drafts are: <data>/drafts, else the user's cache."""
    data = os.getenv("AEHUB_DATA_DIR", "").strip()
    base = Path(data) if data else Path.home() / ".cache" / "aehub"
    return base / "drafts"


def folder_of(session_id: str, create: bool = False) -> Path:
    if not session_id:
        raise DraftError("Drafts belong to a conversation, and this call has none.")
    folder = root() / hashlib.sha256(session_id.encode("utf-8")).hexdigest()[:32]
    if create:
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    return folder


def clean_name(raw: str) -> str:
    """One safe file name, or DraftError."""
    name = unicodedata.normalize("NFC", str(raw or "")).strip()
    # Only the last part: a folder in the name is not followed.
    name = re.split(r"[\\/]", name)[-1].strip()
    name = _REFUSED_CHARS.sub("_", name).strip(" .")
    if not name or name in {".", ".."}:
        raise DraftError("Give the draft a file name, such as report.md.")
    if _RESERVED.match(name):
        name = "_" + name
    if len(name) > MAX_NAME_CHARS:
        stem, suffix = os.path.splitext(name)
        name = stem[: MAX_NAME_CHARS - len(suffix[:20])] + suffix[:20]
    return name


def kind_of(name: str) -> tuple[str, str]:
    suffix = Path(name).suffix.lower()
    if suffix in IMAGE_TYPES:
        return "image", IMAGE_TYPES[suffix]
    if suffix in TEXT_SUFFIXES:
        return "text", "text/plain; charset=utf-8"
    return "file", mimetypes.guess_type(name)[0] or "application/octet-stream"


def _regular(path: Path) -> Optional[os.stat_result]:
    try:
        info = path.lstat()
    except OSError:
        return None
    return info if stat.S_ISREG(info.st_mode) else None


def _entries(folder: Path) -> Iterator[tuple[Path, os.stat_result]]:
    if not folder.is_dir():
        return
    for path in folder.iterdir():
        if path.name.startswith("."):
            continue
        info = _regular(path)
        if info is not None:
            yield path, info


def list_drafts(session_id: str) -> List[Draft]:
    found = []
    for path, info in _entries(folder_of(session_id)):
        kind, mime = kind_of(path.name)
        found.append(Draft(name=path.name, size=info.st_size, modified=info.st_mtime, kind=kind, mime=mime))
    return sorted(found, key=lambda draft: draft.modified, reverse=True)


def path_of(session_id: str, name: str) -> Path:
    """The draft's file, a regular file inside the chat's folder; DraftError otherwise."""
    cleaned = clean_name(name)
    if cleaned != name:
        raise DraftError(f"{name} is not a draft of this conversation.", status=404)
    path = folder_of(session_id) / cleaned
    if _regular(path) is None:
        raise DraftError(f"{name} is not a draft of this conversation.", status=404)
    return path


def read(session_id: str, name: str, limit: int = MAX_DRAFT_BYTES) -> bytes:
    path = path_of(session_id, name)
    with open(path, "rb") as handle:
        return handle.read(limit)


def save(session_id: str, name: str, body: bytes) -> tuple[Draft, bool]:
    """Write a draft (replacing one with its name); (draft, replaced)."""
    cleaned = clean_name(name)
    if len(body) > MAX_DRAFT_BYTES:
        mb = MAX_DRAFT_BYTES // (1024 * 1024)
        raise DraftError(f"A draft can be at most {mb} MB.", status=413)
    folder = folder_of(session_id, create=True)
    existing: Dict[str, int] = {path.name: info.st_size for path, info in _entries(folder)}
    replaced = cleaned in existing
    if not replaced and len(existing) >= MAX_DRAFTS:
        count = MAX_DRAFTS
        raise DraftError(f"This conversation already has {count} drafts: delete some first.", status=413)
    total = sum(existing.values()) - existing.get(cleaned, 0) + len(body)
    if total > MAX_CHAT_BYTES:
        mb = MAX_CHAT_BYTES // (1024 * 1024)
        raise DraftError(f"The drafts of a conversation can take at most {mb} MB.", status=413)
    target = folder / cleaned
    if target.exists() and _regular(target) is None:
        raise DraftError(f"{cleaned} is not a draft of this conversation.", status=409)
    handle, temp = tempfile.mkstemp(prefix=".writing-", dir=folder)
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(body)
        os.replace(temp, target)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
    kind, mime = kind_of(cleaned)
    return Draft(name=cleaned, size=len(body), modified=time.time(), kind=kind, mime=mime), replaced


def delete(session_id: str, name: str) -> None:
    path_of(session_id, name).unlink()


def collect(session_id: str, out: Path) -> List[Draft]:
    """
    The files a sandboxed run left in its output folder, kept as drafts:
    regular files only (links and devices are ignored, never followed), at
    most MAX_COLLECTED, each within the limits; a sub-folder's file keeps its
    path in its name (charts/a.png -> charts_a.png).
    """
    made: List[Draft] = []
    if not out.is_dir() or out.is_symlink():
        return made
    for base, folders, files in os.walk(out, followlinks=False):
        folders[:] = sorted(folder for folder in folders if not (Path(base) / folder).is_symlink())
        for file_name in sorted(files):
            if len(made) >= MAX_COLLECTED:
                return made
            path = Path(base) / file_name
            info = _regular(path)
            if info is None or info.st_size > MAX_DRAFT_BYTES:
                continue
            relative = path.relative_to(out).as_posix().replace("/", "_")
            try:
                with open(path, "rb") as handle:
                    body = handle.read(MAX_DRAFT_BYTES + 1)
                made.append(save(session_id, relative, body)[0])
            except (DraftError, OSError):
                continue
    return made


def downloads_folder() -> Path:
    """Where Save to computer puts a draft: the user's Downloads, else home."""
    folder = Path.home() / "Downloads"
    return folder if folder.is_dir() else Path.home()


def free_name(folder: Path, name: str) -> Path:
    """name, or "name (1).ext", "name (2).ext"... : never an existing file."""
    target = folder / name
    stem, suffix = os.path.splitext(name)
    number = 1
    while target.exists() or target.is_symlink():
        target = folder / f"{stem} ({number}){suffix}"
        number += 1
    return target


def save_to_computer(session_id: str, name: str, folder: Path) -> Path:
    """Copy a draft into a folder of the computer, never replacing a file."""
    body = read(session_id, name)
    if not folder.is_dir():
        raise DraftError(f"{folder} is not a folder.", status=400)
    while True:
        target = free_name(folder, name)
        try:
            # O_EXCL: a file that appears meanwhile is never overwritten.
            descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o644)
        except FileExistsError:
            continue
        break
    try:
        with os.fdopen(descriptor, "wb") as out:
            out.write(body)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return target


__all__ = [
    "Draft",
    "DraftError",
    "MAX_DRAFT_BYTES",
    "PREVIEW_BYTES",
    "SANDBOX_OUT",
    "clean_name",
    "collect",
    "current_session",
    "delete",
    "downloads_folder",
    "folder_of",
    "free_name",
    "kind_of",
    "list_drafts",
    "path_of",
    "read",
    "reset_session",
    "root",
    "save",
    "save_to_computer",
    "set_session",
]
