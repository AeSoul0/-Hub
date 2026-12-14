"""
@file backend/app/memory/catch_up.py
@description Vectors brought up to the current embedder in the background
(ADR-095).

Search compares only vectors made by the current embedder. When it changes
(the desktop app moved from "hash" to the MiniLM model in 1.0.2, or the owner
picked another model) the memories and documents embedded before are found
by full text only until they are embedded again. The Memory page has a
button for it (`POST /api/memory/reembed`); this does the same on its own:

- a while after the start, then every CATCH_UP_EVERY_SECONDS while some
  vector is stale; in small batches, each in a thread, so the event loop and
  the database are never held long;
- every scope (workspace and principal, documents included);
- when the embedder cannot load (no network for the first download), it
  waits for the next round: nothing is lost, recall runs on full text;
- off when the memory is off.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Callable, List, Optional, Tuple

from app.memory.embeddings import get_embedder
from app.memory.retrieval import memory_enabled

logger = logging.getLogger(__name__)

FIRST_ROUND_SECONDS = 60.0
CATCH_UP_EVERY_SECONDS = 600.0
BATCH = 100
# A pause between batches: a search or a run in between is never kept waiting long.
PAUSE_SECONDS = 0.5


def stale_scopes(session_factory: Optional[Callable[[], Any]] = None) -> List[Tuple[str, str]]:
    """The (workspace, principal) pairs holding a vector of another embedder, or none."""
    from sqlalchemy import or_

    from app.core import db as core_db
    from app.domain.models.memory import MemoryChunk

    name = get_embedder().name
    factory = session_factory or core_db.SessionLocal
    with factory() as db:
        rows = (
            db.query(MemoryChunk.workspace_id, MemoryChunk.principal_id)
            .filter(or_(MemoryChunk.embedder.is_(None), MemoryChunk.embedder != name))
            .distinct()
            .all()
        )
    return [(str(workspace), str(principal)) for workspace, principal in rows]


def catch_up_once(session_factory: Optional[Callable[[], Any]] = None, batch: int = BATCH) -> int:
    """
    One batch per stale scope; how many vectors were made. Blocking: call it in
    a thread. Raises when the embedder cannot load.
    """
    from app.memory.store import MemoryStore

    done = 0
    for workspace, principal in stale_scopes(session_factory):
        store = MemoryStore(workspace, principal, session_factory=session_factory)
        done += store.reembed(limit=batch)
    return done


async def _batch(session_factory: Optional[Callable[[], Any]]) -> int:
    """
    One round of batches in a thread. A stop (the engine closing) waits for
    the batch to end: a cancelled coroutine does not stop its thread, which
    would go on writing while the database closes.
    """
    work = asyncio.ensure_future(asyncio.to_thread(catch_up_once, session_factory))
    try:
        return await asyncio.shield(work)
    except asyncio.CancelledError:
        await asyncio.wait([work])
        raise


async def catch_up_vectors(
    first: float = FIRST_ROUND_SECONDS,
    every: float = CATCH_UP_EVERY_SECONDS,
    session_factory: Optional[Callable[[], Any]] = None,
) -> None:
    """Run for the life of the process; cancelled at shutdown."""
    await asyncio.sleep(first)
    while True:
        total = 0
        try:
            if memory_enabled():
                while True:
                    done = await _batch(session_factory)
                    total += done
                    if not done:
                        break
                    await asyncio.sleep(PAUSE_SECONDS)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - the next round tries again; recall runs on full text meanwhile
            logger.warning("Memory vectors not brought up to date yet: %s", exc)
        if total:
            logger.info("Memory: %d vector(s) embedded again with %s.", total, get_embedder().name)
        await asyncio.sleep(every)


__all__ = ["catch_up_once", "catch_up_vectors", "stale_scopes"]
