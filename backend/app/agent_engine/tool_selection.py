"""
@file backend/app/agent_engine/tool_selection.py
@description The skill index (roadmap M15, ADR-021): which tools a run sees.

A SQLite database of its own (AEHUB_SKILL_INDEX_PATH, default
~/.cache/aehub/skill_index.sqlite3), apart from the application database,
with an FTS5 table over each tool's name, description and examples. At the
start of a run, select_tools() picks from the user's task, and only from it,
the AEHUB_TOOL_TOP_K best tools (BM25); the model is shown those, and the
PolicyEngine refuses a call to any other tool in that run, so an injected
instruction cannot reach a tool the task never called for.

Tools disabled in the Control Plane (AEHUB_DISABLED_TOOLS, F5) are not
indexed. AEHUB_TOOL_SELECTION and AEHUB_TOOL_TOP_K are runtime settings:
a change applies to the next run.

Everything is exposed, as before, when:
- AEHUB_TOOL_SELECTION=off;
- the catalog has no more than k tools;
- no word of the task matches any tool (a request in other words must not
  lose the right tool);
- the index cannot be used (no FTS5, unreadable file).

The index is rebuilt when the registry's signature (names, descriptions,
examples) changes.

A tool that stands for many things (use_skill: one entry per imported
skill, ADR-109) is indexed as one document per entry, so each is found on
its own: one long text would rank low in BM25 and be cut by the embedder
(256 tokens), leaving most skills unseen. A hit on any entry picks the
tool; the k counts tools, never entries.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.core.runtime_config import config_value
from app.core.security import disabled_tools
from app.memory.retrieval import VectorCache, rrf_fuse

logger = logging.getLogger(__name__)

_TOOL_VECTORS = VectorCache()

DEFAULT_TOP_K = 6

# Tools every run sees besides the selected ones: the plan of a long task
# (N7) is not named by the task's words.
ALWAYS_TOOLS = ("plan_steps", "plan_step")

# Tools shown together: picking one picks the others that exist (the search
# over the imported skills and the tool that reads one, ADR-109).
TOGETHER = (("use_skill", "find_skill"),)

# An index document of one entry of a tool is named "<tool>#<n>".
ENTRY_MARK = "#"

# Words that say nothing about which tool is needed.
_STOPWORDS = frozenset(
    """
    the and for with that this from what when where which about into your you
    please can could would should tell give show me my mine our are was were is
    il lo la le gli una uno del della dei delle che chi per con sul sulla nel
    nella mio mia miei mie tuo tua sono come cosa quando dove puoi vorrei
    """.split()
)


def _terms(text: str) -> List[str]:
    """
    Lowercase word stems of a task: a crude stemmer for Italian and English
    ("documenti" and "documento" share "documen").
    """
    words = re.findall(r"[^\W\d_]{3,}", text.lower())
    stems: List[str] = []

    for word in words:
        if word in _STOPWORDS:
            continue
        stem = word[: max(4, len(word) - 2)] if len(word) > 5 else word
        if stem not in stems:
            stems.append(stem)

    return stems[:32]


def terms(text: str) -> List[str]:
    """The stems of a text, as the skill index reads them."""
    return _terms(text)


def _tool_of(document: str) -> str:
    return document.split(ENTRY_MARK, 1)[0]


def _tools_in(ranking: List[str]) -> List[str]:
    """A ranking of documents as a ranking of tools: each tool at its best place."""
    tools: List[str] = []
    for document in ranking:
        tool = _tool_of(document)
        if tool not in tools:
            tools.append(tool)
    return tools


def _documents(registry: Any) -> List[Tuple[str, str]]:
    documents: List[Tuple[str, str]] = []
    disabled = disabled_tools()

    for name in registry.get_registered_tool_names():
        # Shown to every run anyway: they take no place of a selected tool.
        if name in disabled or name in ALWAYS_TOOLS:
            continue
        metadata = registry.get_tool_metadata(name)
        if metadata is None:
            continue
        body = " ".join(
            [
                name.replace("_", " "),
                metadata.description,
                " ".join(getattr(metadata, "examples", []) or []),
            ]
        )
        documents.append((name, body))
        spoken = name.replace("_", " ")
        for number, entry in enumerate(getattr(metadata, "index_entries", []) or []):
            documents.append((f"{name}{ENTRY_MARK}{number}", f"{spoken} {entry}"))

    return documents


def _signature(documents: List[Tuple[str, str]]) -> str:
    return hashlib.sha256(json.dumps(documents, sort_keys=True).encode("utf-8")).hexdigest()


def index_path() -> str:
    configured = os.getenv("AEHUB_SKILL_INDEX_PATH", "").strip()

    if configured:
        return configured

    folder = Path.home() / ".cache" / "aehub"
    folder.mkdir(parents=True, exist_ok=True)
    return str(folder / "skill_index.sqlite3")


class SkillIndex:
    """
    One SQLite file; rebuilt in place when the catalog changes.
    """

    def __init__(self, path: str) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._connection = sqlite3.connect(path, check_same_thread=False)
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE VIRTUAL TABLE IF NOT EXISTS tools
                USING fts5(name UNINDEXED, body, tokenize = 'unicode61 remove_diacritics 2');
            """
        )

    def sync(self, documents: List[Tuple[str, str]]) -> None:
        signature = _signature(documents)

        with self._lock:
            row = self._connection.execute("SELECT value FROM meta WHERE key = 'signature'").fetchone()
            if row and row[0] == signature:
                return

            with self._connection:
                self._connection.execute("DELETE FROM tools")
                self._connection.executemany("INSERT INTO tools (name, body) VALUES (?, ?)", documents)
                self._connection.execute(
                    "INSERT INTO meta (key, value) VALUES ('signature', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (signature,),
                )

    def search(self, task: str, limit: int) -> List[str]:
        stems = _terms(task)
        if not stems:
            return []

        # Each stem is quoted (no FTS5 operators from the task) and matched
        # as a prefix.
        expression = " OR ".join('"{}"*'.format(stem.replace('"', "")) for stem in stems)

        with self._lock:
            rows = self._connection.execute(
                "SELECT name FROM tools WHERE tools MATCH ? ORDER BY bm25(tools) LIMIT ?",
                (expression, limit),
            ).fetchall()

        return [row[0] for row in rows]


_indexes: Dict[str, SkillIndex] = {}
_indexes_lock = threading.Lock()


def _index() -> SkillIndex:
    path = index_path()

    with _indexes_lock:
        if path not in _indexes:
            _indexes[path] = SkillIndex(path)
        return _indexes[path]


def top_k() -> int:
    try:
        return max(1, int(config_value("AEHUB_TOOL_TOP_K", str(DEFAULT_TOP_K)) or DEFAULT_TOP_K))
    except ValueError:
        return DEFAULT_TOP_K


def selection_enabled() -> bool:
    return (config_value("AEHUB_TOOL_SELECTION", "on") or "on").strip().lower() != "off"


def selection_status(registry: Any) -> Dict[str, Any]:
    """
    What the Control Plane shows of the index: on or off, k, how many tools
    it can pick from, and whether it narrows anything at all.
    """
    tools = len({_tool_of(name) for name, _ in _documents(registry)})
    enabled = selection_enabled()
    limit = top_k()

    return {
        "enabled": enabled,
        "top_k": limit,
        "tools": tools,
        "active": enabled and tools > limit,
    }


def _semantic_tools(
    task: str,
    documents: List[Tuple[str, str]],
    limit: int,
    *,
    lexical_empty: bool,
) -> List[str]:
    """
    Semantic ranking of registered tools over their descriptions and examples,
    used when lexical BM25 finds nothing or misses phrasing/synonyms.
    """
    if not task or not task.strip() or not documents:
        return []

    doc_map = dict(documents)
    signature = _signature(documents)
    try:
        from app.memory.embeddings import cosine_similarity, get_embedder

        embedder = get_embedder()
        is_hash = str(getattr(embedder, "name", "")) == "hash-v1"
        if lexical_empty:
            min_sim = 0.25 if is_hash else 0.35
        else:
            min_sim = 0.30 if is_hash else 0.42
        vectors = _TOOL_VECTORS.vectors(doc_map, signature, embedder)
        query_vector = embedder.embed(task)
    except Exception as exc:  # noqa: BLE001 - offline or missing embedder falls back to lexical BM25
        logger.warning("Tool semantic index unavailable, using lexical only: %s", exc)
        return []

    scores: Dict[str, float] = {}
    for name, _ in documents:
        similarity = cosine_similarity(query_vector, vectors[name])
        if similarity >= min_sim:
            scores[name] = similarity

    return sorted(scores, key=lambda key: scores[key], reverse=True)[:limit]


def select_tools(registry: Any, task: str) -> Optional[List[str]]:
    """
    The tools a run with this task is shown, or None for all of them.
    """
    if not selection_enabled():
        return None

    documents = _documents(registry)
    limit = top_k()
    tools = {_tool_of(name) for name, _ in documents}

    if len(tools) <= limit:
        return None

    # Enough documents that the entries of one tool cannot hide k tools.
    depth = limit + len(documents) - len(tools)

    try:
        index = _index()
        index.sync(documents)
        lexical = _tools_in(index.search(task, depth))
    except sqlite3.Error as exc:
        logger.warning("Skill index unavailable, exposing every tool: %s", exc)
        return None

    semantic = _tools_in(_semantic_tools(task, documents, depth, lexical_empty=not lexical))
    if not lexical and not semantic:
        return None

    picked = {name for name, _ in rrf_fuse([lexical, semantic])[:limit]}
    present = set(registry.get_registered_tool_names())
    blocked = disabled_tools()
    for group in TOGETHER:
        if picked & set(group):
            picked |= {name for name in group if name in present and name not in blocked}
    always = {name for name in ALWAYS_TOOLS if name in present and name not in blocked}
    return sorted(picked | always)


__all__ = [
    "ALWAYS_TOOLS",
    "ENTRY_MARK",
    "TOGETHER",
    "DEFAULT_TOP_K",
    "SkillIndex",
    "index_path",
    "select_tools",
    "selection_enabled",
    "selection_status",
    "terms",
    "top_k",
]
