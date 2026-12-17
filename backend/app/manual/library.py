"""
@file backend/app/manual/library.py
@description ÆHub's documentation, the .md pages of docs/, for the app and
for the models (roadmap point 15, ADR-115).

- **Where**: `AEHUB_DOCS_DIR` (environment only), else the `docs` folder
  next to `backend` (in the repository and in the desktop bundle alike).
  Missing: every function answers that the documentation is not available.
- **What**: every .md under it, read as UTF-8, at most MAX_PAGE_BYTES each;
  links and anything outside the folder are never followed. Pictures the
  pages show (png, jpg, gif, webp, never svg) can be read too.
- **Search**: the words of the question, accents and case ignored, in the
  pages' titles, headings and text; each hit names the page, the heading
  above it and a short passage. A model reads one section at a time
  (`section`), not a whole page, so the context stays small.

The pages are read again when they change on disk (by modification time).
"""

from __future__ import annotations

import os
import re
import threading
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

MAX_PAGE_BYTES = 1_000_000
MAX_PAGES = 400
MAX_IMAGE_BYTES = 5_000_000
MAX_SECTION_CHARS = 6_000
SNIPPET_CHARS = 220
IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}

# The order of the groups in the app: the owner's pages first.
GROUPS: Tuple[str, ...] = ("user", "general", "developers", "architecture", "security", "releases", "adr", "coverage")

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(```|~~~)")


class ManualError(ValueError):
    """A page or picture that cannot be read; status says how to answer."""

    def __init__(self, message: str, status: int = 404) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Heading:
    level: int
    text: str
    slug: str
    line: int


@dataclass
class Page:
    path: str
    group: str
    title: str
    text: str
    headings: List[Heading] = field(default_factory=list)


def root() -> Optional[Path]:
    """The docs folder, or None when this installation has none."""
    configured = os.environ.get("AEHUB_DOCS_DIR", "").strip()
    folder = Path(configured) if configured else Path(__file__).resolve().parents[3] / "docs"
    return folder if folder.is_dir() else None


def plain(text: str) -> str:
    """Lowercase, no accents: how the search compares words."""
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(char for char in text if not unicodedata.combining(char))


def slug(text: str) -> str:
    """
    A heading's anchor, as GitHub writes it (and the app's viewer): lowercase,
    no punctuation but "-" and "_", spaces to "-". Accented letters stay.
    """
    text = re.sub(r"`|\*\*|__|\[|\]\([^)]*\)", "", text.strip().lower())
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def headings_of(text: str) -> List[Heading]:
    """The headings of a page, outside code blocks, with unique anchors."""
    found: List[Heading] = []
    seen: Dict[str, int] = {}
    fenced = False
    for number, line in enumerate(text.splitlines()):
        if _FENCE.match(line):
            fenced = not fenced
            continue
        match = None if fenced else _HEADING.match(line)
        if match is None:
            continue
        title = match.group(2).strip()
        base = slug(title)
        count = seen.get(base, 0)
        seen[base] = count + 1
        found.append(Heading(len(match.group(1)), title, base if count == 0 else f"{base}-{count}", number))
    return found


def _group(relative: str) -> str:
    first = relative.split("/", 1)[0]
    if "/" not in relative:
        return "general"
    return first if first in GROUPS else "general"


def _inside(folder: Path, candidate: Path) -> bool:
    try:
        candidate.resolve().relative_to(folder.resolve())
    except (OSError, ValueError):
        return False
    return True


_CACHE: Dict[str, Tuple[float, int, Page]] = {}
_LOCK = threading.Lock()


def _read_page(folder: Path, path: Path) -> Optional[Page]:
    relative = path.relative_to(folder).as_posix()
    try:
        info = path.lstat()
    except OSError:
        return None
    if not path.is_file() or path.is_symlink() or info.st_size > MAX_PAGE_BYTES:
        return None
    with _LOCK:
        cached = _CACHE.get(relative)
    if cached and cached[0] == info.st_mtime and cached[1] == info.st_size:
        return cached[2]
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    headings = headings_of(text)
    title = next((heading.text for heading in headings if heading.level == 1), path.stem)
    page = Page(relative, _group(relative), title, text, headings)
    with _LOCK:
        _CACHE[relative] = (info.st_mtime, info.st_size, page)
    return page


def pages() -> List[Page]:
    """Every page, by group, then by path; empty when there is no documentation."""
    folder = root()
    if folder is None:
        return []
    found: List[Page] = []
    for directory, folders, files in os.walk(folder, followlinks=False):
        folders[:] = sorted(name for name in folders if not name.startswith("."))
        for name in sorted(files):
            if not name.lower().endswith(".md"):
                continue
            path = Path(directory) / name
            if not _inside(folder, path):
                continue
            page = _read_page(folder, path)
            if page is not None:
                found.append(page)
            if len(found) >= MAX_PAGES:
                break
        if len(found) >= MAX_PAGES:
            break
    order = {group: index for index, group in enumerate(GROUPS)}
    return sorted(found, key=lambda page: (order.get(page.group, len(GROUPS)), page.path))


def _clean(path: str) -> str:
    path = (path or "").replace("\\", "/").strip().lstrip("/")
    if not path or any(part in ("", ".", "..") for part in path.split("/")):
        raise ManualError("No such page in the documentation.")
    return path


def page(path: str) -> Page:
    """One page by its path under docs/ ("user/guide.md")."""
    if root() is None:
        raise ManualError("The documentation is not available in this installation.", 503)
    wanted = _clean(path)
    found = next((item for item in pages() if item.path == wanted), None)
    if found is None:
        raise ManualError("No such page in the documentation.")
    return found


def image(path: str) -> Tuple[bytes, str]:
    """A picture a page shows: its bytes and type. Only pictures, never svg."""
    folder = root()
    if folder is None:
        raise ManualError("The documentation is not available in this installation.", 503)
    wanted = folder / _clean(path)
    kind = IMAGE_TYPES.get(wanted.suffix.lower())
    if kind is None or wanted.is_symlink() or not wanted.is_file() or not _inside(folder, wanted):
        raise ManualError("No such picture in the documentation.")
    if wanted.stat().st_size > MAX_IMAGE_BYTES:
        raise ManualError("The picture is too large.", 413)
    return wanted.read_bytes(), kind


def _sections(item: Page) -> List[Tuple[Optional[Heading], str]]:
    """The page cut at its headings: (heading, its text up to the next one)."""
    lines = item.text.splitlines()
    cuts = [heading.line for heading in item.headings]
    parts: List[Tuple[Optional[Heading], str]] = []
    if not cuts or cuts[0] > 0:
        parts.append((None, "\n".join(lines[: cuts[0] if cuts else len(lines)])))
    for index, heading in enumerate(item.headings):
        end = cuts[index + 1] if index + 1 < len(cuts) else len(lines)
        parts.append((heading, "\n".join(lines[heading.line : end])))
    return parts


def section(path: str, heading: str = "") -> Tuple[Page, Optional[Heading], str, bool]:
    """
    The part of a page under one heading (by its text or anchor), or the
    page's start when no heading is named; cut at MAX_SECTION_CHARS.
    Returns (page, heading, text, cut).
    """
    item = page(path)
    wanted = heading.strip().lstrip("#").strip()
    parts = _sections(item)
    if wanted:
        key = plain(wanted)
        chosen = next(
            (
                part
                for part in parts
                if part[0] is not None and (plain(part[0].text) == key or part[0].slug == slug(wanted))
            ),
            None,
        )
        if chosen is None:
            path = item.path
            raise ManualError(f"No heading '{wanted}' on {path}.")
    else:
        chosen = parts[0]
    text = chosen[1]
    cut = len(text) > MAX_SECTION_CHARS
    return item, chosen[0], text[:MAX_SECTION_CHARS], cut


@dataclass(frozen=True)
class Hit:
    path: str
    title: str
    group: str
    heading: str
    anchor: str
    snippet: str
    score: float


def readable(text: str) -> str:
    """Markdown as a reader sees it, for a passage: no marks, tables or link targets."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*\|?(\s*:?-{3,}:?\s*\|)+\s*:?-*:?\s*$", " ", text, flags=re.MULTILINE)
    text = re.sub(r"`{3}[^\n]*|`|\*\*|__|^\s*>\s?", "", text, flags=re.MULTILINE)
    text = re.sub(r"\s*\|\s*", " · ", text)
    return re.sub(r"(?:\s*·)+\s*", " · ", text).strip(" ·\n")


def _snippet(text: str, terms: List[str]) -> str:
    lines = text.splitlines()
    if lines and _HEADING.match(lines[0]):
        lines = lines[1:]  # the heading is shown beside the passage already
    flat = re.sub(r"\s+", " ", readable("\n".join(lines))).strip()
    lowered = plain(flat)
    at = min((lowered.find(term) for term in terms if lowered.find(term) >= 0), default=0)
    start = max(0, at - SNIPPET_CHARS // 3)
    piece = flat[start : start + SNIPPET_CHARS]
    return ("…" if start > 0 else "") + piece + ("…" if start + SNIPPET_CHARS < len(flat) else "")


def search(query: str, limit: int = 10, groups: Optional[Tuple[str, ...]] = None) -> List[Hit]:
    """The sections that hold the words of the query, best first."""
    terms = [term for term in re.findall(r"[\w/{}.-]+", plain(query)) if len(term) > 1][:12]
    if not terms:
        return []
    phrase = " ".join(plain(query).replace("`", "").split())
    hits: List[Hit] = []
    for item in pages():
        if groups and item.group not in groups:
            continue
        title = plain(item.title)
        for heading, text in _sections(item):
            body = plain(text)
            found = [term for term in terms if term in body]
            if not found:
                continue
            name = plain(heading.text).replace("`", "").strip() if heading else ""
            score: float = sum(min(body.count(term), 5) for term in found)
            score += 4 * sum(1 for term in terms if term in name) + 2 * sum(1 for term in terms if term in title)
            score *= len(found) / len(terms)
            # The whole question in a heading ("GET /api/runs") beats words scattered in a page.
            if name and phrase == name:
                score += 30
            elif name and phrase in name:
                score += 10
            hits.append(
                Hit(
                    item.path,
                    item.title,
                    item.group,
                    heading.text if heading else item.title,
                    heading.slug if heading else "",
                    _snippet(text, terms),
                    round(score, 3),
                )
            )
    hits.sort(key=lambda hit: (-hit.score, hit.path))
    return hits[: max(1, min(limit, 50))]


__all__ = [
    "GROUPS",
    "Heading",
    "Hit",
    "ManualError",
    "Page",
    "headings_of",
    "image",
    "page",
    "pages",
    "plain",
    "readable",
    "root",
    "search",
    "section",
    "slug",
]
