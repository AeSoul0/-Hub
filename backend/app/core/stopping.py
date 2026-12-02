"""
@file backend/app/core/stopping.py
@description Stopping a tool that runs in a thread (Z4).

A run stopped by the user cancels its asyncio task at once, but a tool that
works in a thread (the document index, a file search) cannot be cancelled
from outside: left alone it would go on in the background. Such a tool runs
through run_stoppable(), which hands it a stop signal; the tool looks at it
between one unit of work and the next (a file, a folder) with check_stop()
and ends there, so what it leaves behind is whole.

- run_stoppable(): run a function in a thread; when the awaiting task is
  cancelled, raise the signal and give the thread STOP_GRACE_SECONDS to
  reach its next check before the cancellation goes on.
- check_stop(): raise ToolStopped if the signal is up; stop_requested()
  just says so. Outside run_stoppable() the signal is never up.
"""

from __future__ import annotations

import asyncio
import threading
from contextvars import ContextVar
from typing import Any, Callable, Optional, TypeVar

T = TypeVar("T")

# Less than the run's own grace (control.CANCEL_GRACE_SECONDS), so the run
# ends after the tool has.
STOP_GRACE_SECONDS = 3.0

_STOP: ContextVar[Optional[threading.Event]] = ContextVar("aehub_tool_stop", default=None)


class ToolStopped(Exception):
    """
    The tool ended early because its run was stopped.
    """


def stop_requested() -> bool:
    signal = _STOP.get()
    return signal is not None and signal.is_set()


def check_stop() -> None:
    if stop_requested():
        raise ToolStopped("Stopped by the user.")


def _retrieve(work: "asyncio.Future[Any]") -> None:
    # A thread that ended with ToolStopped after the stop: nobody reads it.
    if not work.cancelled():
        work.exception()


async def run_stoppable(func: Callable[..., T], *args: Any, **kwargs: Any) -> T:
    """
    asyncio.to_thread(func, ...), with a stop signal the function can check.
    """
    signal = threading.Event()
    token = _STOP.set(signal)

    try:
        # The task copies the context now: the thread sees this signal.
        work = asyncio.ensure_future(asyncio.to_thread(func, *args, **kwargs))
    finally:
        _STOP.reset(token)

    work.add_done_callback(_retrieve)

    try:
        return await asyncio.shield(work)
    except asyncio.CancelledError:
        signal.set()
        # Let the thread finish the unit of work it is on.
        await asyncio.wait({work}, timeout=STOP_GRACE_SECONDS)
        raise


__all__ = [
    "STOP_GRACE_SECONDS",
    "ToolStopped",
    "check_stop",
    "run_stoppable",
    "stop_requested",
]
