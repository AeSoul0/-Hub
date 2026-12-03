"""
@file backend/app/core/login_guard.py
@description The guard of the access key (Z5, ADR-055): a limit on the
wrong keys and a temporary block that grows with each new block.

Only wrong keys count, per address: the right key empties the count. After
MAX_FAILURES wrong keys within FAILURE_WINDOW the address is blocked for
FIRST_BLOCK seconds. Each new block in the next BLOCK_MEMORY doubles the
time, up to LONGEST_BLOCK. While blocked, the key is not even checked, so a
guess made then can never succeed.

The state lives in the cache (Redis, or the in-process cache of the desktop
app): a restart of Redis empties it, a restart of the backend alone does not.
"""

from __future__ import annotations

import logging
import math
import time

from app.core.cache import CacheService

logger = logging.getLogger(__name__)

MAX_FAILURES = 5
FAILURE_WINDOW = 15 * 60
FIRST_BLOCK = 5 * 60
LONGEST_BLOCK = 60 * 60
BLOCK_MEMORY = 24 * 60 * 60


def _keys(address: str) -> tuple[str, str, str]:
    return (
        f"login_guard:failures:{address}",
        f"login_guard:blocked:{address}",
        f"login_guard:blocks:{address}",
    )


async def blocked_for(address: str) -> int:
    """Seconds this address is still blocked for; 0 when it may try."""
    client = await CacheService.get_client()
    _, blocked, _ = _keys(address)
    until = await client.get(blocked)
    if until is None:
        return 0
    return max(math.ceil(float(until) - time.time()), 0)


async def record_failure(address: str) -> int:
    """
    Count one wrong key. Returns the seconds of the block it starts, or 0
    when the address may still try.
    """
    client = await CacheService.get_client()
    failures, blocked, blocks = _keys(address)

    count = await client.incr(failures)
    if count == 1:
        await client.expire(failures, FAILURE_WINDOW)
    if count < MAX_FAILURES:
        return 0

    level = await client.incr(blocks)
    await client.expire(blocks, BLOCK_MEMORY)
    seconds = int(min(FIRST_BLOCK * 2 ** (int(level) - 1), LONGEST_BLOCK))

    await client.set(blocked, str(time.time() + seconds), ex=seconds)
    await client.delete(failures)
    logger.warning("Access key: %s wrong keys from %s, blocked for %s s.", count, address, seconds)
    return seconds


async def record_success(address: str) -> None:
    """The right key: the count of this address starts again."""
    client = await CacheService.get_client()
    for key in _keys(address):
        await client.delete(key)


def minutes(seconds: int) -> int:
    """The block said in whole minutes, never 0."""
    return max(1, -(-seconds // 60))


__all__ = [
    "FIRST_BLOCK",
    "LONGEST_BLOCK",
    "MAX_FAILURES",
    "blocked_for",
    "minutes",
    "record_failure",
    "record_success",
]
