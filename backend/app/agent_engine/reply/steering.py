"""
@file backend/app/agent_engine/reply/steering.py
@description Steering a live command (roadmap point 5): a message written
while Aurora works on a command reaches that command's run instead of
waiting for it to end.

The orchestrator opens a SteerInbox for each live command of the Nucleo
(`steering`). POST /api/orchestrator/steer adds a note to it; the run takes
the notes at the start of each of its turns (`read_steers`) and keeps them
in its worker context, so every later turn shows them to the model after
the task and the tool results. The model input is rebuilt on every turn
(model_input.py), so this works the same for every provider.

A run that ends while it has not read a note does not lose it: when the
command ends, the notes still unread go back to the Nucleo
(`answer.steer_unread`), which sends them as the next message. An answer
written while a note arrived is written again with the note, if the run
has a turn left.

Only the command's own run reads its inbox: the first run that takes from
it owns it, so a subagent started by that run never reads its parent's
notes. The inbox lives in this process only: after a restart of ÆHub there
is no run to steer, and the Nucleo keeps the message in its queue.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# A note is a message, not a document: longer ones go in the queue instead.
MAX_NOTE_CHARS = 4000
# Notes one command can take; past this, the Nucleo queues the message.
MAX_NOTES = 10

ACCEPTED = "accepted"
NOT_RUNNING = "not_running"
FULL = "full"


@dataclass
class SteerNote:
    """One message written while the command was worked on."""

    id: str
    text: str


@dataclass
class SteerInbox:
    """The notes of one live command, and the run that reads them."""

    owner: str
    command_id: str
    session_id: str = ""
    workspace_id: str = ""
    notes: List[SteerNote] = field(default_factory=list)
    read: int = 0
    run_id: Optional[str] = None

    def unread(self) -> List[SteerNote]:
        return self.notes[self.read :]

    def take(self, run_id: str) -> List[SteerNote]:
        """The notes not read yet, for the command's own run only."""
        if self.run_id is None:
            self.run_id = run_id
        if run_id != self.run_id:
            return []
        taken = self.unread()
        self.read = len(self.notes)
        return taken


# The open inboxes, by (principal id, command id): a principal steers only
# its own commands.
_inboxes: Dict[Tuple[str, str], SteerInbox] = {}
_current: ContextVar[Optional[SteerInbox]] = ContextVar("aehub_steer_inbox", default=None)


def current_inbox() -> Optional[SteerInbox]:
    """The inbox of the command being answered in this task, if any."""
    return _current.get()


def steer(owner: str, command_id: str, note_id: str, text: str) -> str:
    """
    Add a note to a running command: ACCEPTED, NOT_RUNNING when the command
    is not running (any more) or FULL when it took MAX_NOTES already.
    """
    inbox = _inboxes.get((owner, command_id))
    if inbox is None:
        return NOT_RUNNING
    if len(inbox.notes) >= MAX_NOTES:
        return FULL
    inbox.notes.append(SteerNote(id=note_id, text=text))
    return ACCEPTED


async def _publish(inbox: SteerInbox, event_type: str, notes: List[SteerNote]) -> None:
    from app.core.event_bus import event_bus

    data: Dict[str, Any] = {
        "command_id": inbox.command_id,
        "notes": [{"id": note.id, "text": note.text} for note in notes],
    }
    try:
        await event_bus.publish(inbox.session_id, event_type, data, workspace_id=inbox.workspace_id)
    except Exception:  # noqa: BLE001 - the Nucleo keeps the note shown as sent
        logger.warning("The %s event of a command was not published.", event_type)


@asynccontextmanager
async def steering(
    owner: str, command_id: str, session_id: str, workspace_id: str
) -> AsyncIterator[Optional[SteerInbox]]:
    """
    Answer a live command with its inbox open. At the end the notes still
    unread go back to the Nucleo (answer.steer_unread).
    """
    if not owner or not command_id:
        yield None
        return
    inbox = SteerInbox(owner=owner, command_id=command_id, session_id=session_id, workspace_id=workspace_id)
    key = (owner, command_id)
    _inboxes[key] = inbox
    token = _current.set(inbox)
    try:
        yield inbox
    finally:
        _current.reset(token)
        if _inboxes.get(key) is inbox:
            del _inboxes[key]
        unread = inbox.unread()
        inbox.read = len(inbox.notes)
        if unread:
            await _publish(inbox, "answer.steer_unread", unread)


async def read_steers(run_id: str, worker_context: Dict[str, Any]) -> bool:
    """
    Take the notes written since the last turn into the run's worker context
    (`steer_notes`), and tell the Nucleo they were read. True when there
    were new ones.
    """
    inbox = current_inbox()
    if inbox is None:
        return False
    taken = inbox.take(run_id)
    if not taken:
        return False
    worker_context.setdefault("steer_notes", []).extend(note.text for note in taken)
    await _publish(inbox, "answer.steered", taken)
    return True


def has_unread(run_id: str) -> bool:
    """Whether notes came for this run that it has not read yet."""
    inbox = current_inbox()
    return bool(inbox is not None and inbox.run_id == run_id and inbox.unread())


def render_steer_notes(notes: List[str]) -> str:
    """The user's notes as the model reads them, after the task and the tool results."""
    lines = "\n".join(f"{index}. {text}" for index, text in enumerate(notes, start=1))
    return (
        "While you were working, the user added these messages, oldest first. "
        "They come from the user, like the task: follow them, and where they "
        "differ from the task, the latest one wins.\n" + lines
    )


__all__ = [
    "ACCEPTED",
    "FULL",
    "MAX_NOTES",
    "MAX_NOTE_CHARS",
    "NOT_RUNNING",
    "SteerInbox",
    "SteerNote",
    "current_inbox",
    "has_unread",
    "read_steers",
    "render_steer_notes",
    "steer",
    "steering",
]
