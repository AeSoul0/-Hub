"""
@file backend/app/documents/browse.py
@description One folder of the allowed folders for the Nucleo's file picker:
its sub-folders and the files a command can attach, with the same refusals
as the file tools (validate_path: ÆHub's own files, hidden files, AppData).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.guardrails import GuardrailException, allowed_directories, validate_path
from app.documents.index import SUPPORTED_SUFFIXES

# What a command can attach (app.agents.command.attachments).
ATTACHABLE = SUPPORTED_SUFFIXES | {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".csv",
    ".tsv",
    ".json",
    ".log",
}
# A folder with more entries shows the first ones, sorted by name.
MAX_ENTRIES = 400


def _entry(path: Path, size: Optional[int]) -> Dict[str, Any]:
    return {"name": path.name or str(path), "path": str(path), "size": size}


def browse(raw_path: str = "") -> Dict[str, Any]:
    """The allowed folders when `raw_path` is empty, else that folder."""
    roots = allowed_directories()
    if not raw_path.strip():
        allowed = [_entry(root, None) for root in roots if root.is_dir()]
        return {"path": None, "parent": None, "folders": allowed, "files": [], "truncated": False}

    folder = validate_path(raw_path)
    if not folder.is_dir():
        raise NotADirectoryError(raw_path)

    folders: List[Dict[str, Any]] = []
    files: List[Dict[str, Any]] = []
    truncated = False
    with os.scandir(folder) as entries:
        for item in sorted(entries, key=lambda entry: entry.name.casefold()):
            if item.name.startswith(".") or item.name.lower() == "appdata":
                continue
            if len(folders) + len(files) >= MAX_ENTRIES:
                truncated = True
                break
            try:
                if item.is_dir():
                    # Refused folders (ÆHub's own) are not shown.
                    folders.append(_entry(validate_path(item.path), None))
                elif item.is_file() and Path(item.name).suffix.lower() in ATTACHABLE:
                    files.append(_entry(validate_path(item.path), item.stat().st_size))
            except (GuardrailException, OSError):
                continue

    parent: Optional[str] = None
    if folder not in roots:
        parent = str(folder.parent)
    return {
        "path": str(folder),
        "parent": parent,
        "folders": folders,
        "files": files,
        "truncated": truncated,
    }
