"""
@file backend/app/api/command_shapes.py
@description The reply of a command (Z3, ADR-050): what POST
/api/orchestrator/ask and /api/orchestrator/listen answer the Nucleo.

One body for every kind of reply: a field is there only when it says
something (the routes leave out the empty ones), so a reply carries its
text and audio and, as the case may be, the instant command that answered
it, the approval it decided, the run that answered and whether the run is
still working or was stopped. Also the message for a running command and
its answer (POST /api/orchestrator/steer, roadmap point 5).
"""

from __future__ import annotations

from typing import Literal, Optional

from app.api.shapes import Shape


class InstantReply(Shape):
    """The command ran at once, without the engine (ADR-035)."""

    tool: str
    ms: int
    success: bool


class CommandReply(Shape):
    # What the voice command was heard as (/listen only).
    heard: Optional[str] = None
    transcription: str
    audio_base64: str
    audio_mime: Optional[str] = None
    instant: Optional[InstantReply] = None
    # The pending approval the text decided; None when it only closed it.
    decision: Optional[Literal["allow", "deny"]] = None
    # A run waits for the owner: the reply is the question to answer.
    awaiting_approval: Optional[bool] = None
    # "sentences": no audio here, the Nucleo speaks the answer piece by piece (N1).
    speak: Optional[Literal["sentences"]] = None
    # Already said sentence by sentence while it was written (ADR-079): not again.
    spoken_live: Optional[bool] = None
    # The run was stopped (by you, the global stop, a limit or the budget).
    stopped: Optional[str] = None
    # Still running when the request stopped waiting (Z1): the answer follows as answer.final.
    working: Optional[bool] = None
    # The run that answered, and whether its history says more than this reply (Z2b).
    run_id: Optional[str] = None
    full_in_run: Optional[bool] = None
    # The voice is off (ADR-087): transcription is the whole answer, in markdown.
    written: Optional[bool] = None
    # Chat mode asks before using the agents (PR 6): why; the reply is the question, "sì" or "no" answers it.
    agent_proposal: Optional[str] = None


class SteerRequest(Shape):
    """A message for a command that is running (roadmap point 5)."""

    command_id: str
    # The Nucleo's id of the message, so its events name it.
    note_id: str
    text: str


class SteerReply(Shape):
    # accepted, not_running (the Nucleo queues the message) or full.
    status: Literal["accepted", "not_running", "full"]
