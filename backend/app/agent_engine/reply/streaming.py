"""
@file backend/app/agent_engine/reply/streaming.py
@description The draft of an answer while the model writes it (N1, ADR-040).

The orchestrator opens a DraftStream for a command asked from the Nucleo
(`streaming_answer`). While it is open, the model adapter streams the reply
and hands every piece of text to it; the stream publishes the text so far as
`answer.delta` on the workspace channel, at most every DRAFT_INTERVAL
seconds, and `answer.reset` when the text was not the answer after all (the
model went on with a tool call, or the Critic sent it back).

It is only a draft: the answer the Nucleo keeps is the one the Critic
accepted and the output guardrail checked, in the reply of the request.
Subagents never write into the draft.

Every draft has a state (ADR-079), shown by the Nucleo as a tag:
- `processing`: the Architect's work, reasoning that will change;
- `refining`: an answer the Critic will check, or is checking, and may send
  back;
- `final`: an answer that will not change: a simple request with no tool
  that changes anything, whose Critic is skipped, or an answer the Critic
  accepted.

With the voice off (ADR-087) nothing is spoken: the draft is only written.
Otherwise only `final` text is spoken while it is written: each finished sentence
passes the output guardrail and goes out as `answer.speak`, so the first
sound comes after one sentence, not the whole answer. The live voice stops
(`answer.hush`) when the text stops being speakable (code, a list, a table,
a long text: the spoken version at the end says it instead) or is not the
answer after all (a tool call: `answer.reset`).
"""

from __future__ import annotations

import logging
import re
import time
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Iterator, List, Optional

from app.agent_engine.timings import note_word

logger = logging.getLogger(__name__)

# Seconds between two drafts on the wire: a few words each, smooth to read.
DRAFT_INTERVAL = 0.08
# Longer drafts are cut: the Nucleo shows the start, the final answer the rest.
MAX_DRAFT_CHARS = 20_000

# The states of a draft (ADR-079).
PROCESSING = "processing"
REFINING = "refining"
FINAL = "final"
STATES = (PROCESSING, REFINING, FINAL)

# A finished sentence: up to its mark and the space after it.
_FINISHED = re.compile(r"\S.*?[.!?…](?=\s)", re.DOTALL)
# Beyond this, an answer is not read whole while it is written: the spoken
# version at the end says it.
LIVE_MAX_CHARS = 1500

_current: ContextVar[Optional["DraftStream"]] = ContextVar("aehub_answer_draft", default=None)


class DraftStream:
    """The text the model has written so far for one command, published as a draft."""

    def __init__(self, session_id: str, workspace_id: str, command_id: str = "") -> None:
        self.session_id = session_id
        self.workspace_id = workspace_id
        # The Nucleo's id of the command, so drafts of commands running
        # together go to the right one.
        self.command_id = command_id
        self.text = ""
        self.published = ""
        self._last = 0.0
        self.state = PROCESSING
        # The sentences said while the answer was written, and whether the
        # live voice was stopped before the end.
        self.said: List[str] = []
        self.hushed = False
        self._said_upto = 0
        # The whole answer was said while it was written: the Nucleo does
        # not say it again at the end.
        self.spoken_whole = False
        # Voice off (ADR-087): the draft is only written, never said.
        from app.agent_engine.reply.spoken import reply_by_voice

        self.by_voice = reply_by_voice()

    async def _publish(self, event_type: str, data: dict[str, Any]) -> None:
        from app.core.event_bus import event_bus

        if self.command_id:
            data = {**data, "command_id": self.command_id}
        if event_type == "answer.delta":
            # The first words on screen (Z1).
            note_word()
        try:
            await event_bus.publish(
                self.session_id, event_type, data, workspace_id=self.workspace_id
            )
        except Exception as exc:  # noqa: BLE001 - a lost draft costs nothing: the answer still arrives
            logger.debug("Draft not delivered: %s", exc)

    async def set_state(self, state: str) -> None:
        """The state of the text from now on; the Nucleo shows it."""
        if state not in STATES or state == self.state:
            return
        self.state = state
        await self._publish("answer.state", {"state": state})

    async def delta(self, piece: str) -> None:
        """More text from the model; published when enough time has passed."""
        if not piece or len(self.text) >= MAX_DRAFT_CHARS:
            return
        self.text = (self.text + piece)[:MAX_DRAFT_CHARS]
        now = time.monotonic()
        if now - self._last >= DRAFT_INTERVAL:
            await self.flush()

    async def flush(self) -> None:
        """Publish what is not on the wire yet, never the spoken block (Z2b)."""
        from app.agent_engine.reply.spoken import visible_draft

        shown = visible_draft(self.text)
        if shown and shown != self.published:
            self._last = time.monotonic()
            self.published = shown
            await self._publish("answer.delta", {"text": shown, "state": self.state})
        if self.state == FINAL and self.by_voice:
            await self._speak(shown, finished=False)

    async def finish(self) -> None:
        """The model ended its answer: the last sentence is said too."""
        from app.agent_engine.reply.spoken import visible_draft

        await self.flush()
        if self.state == FINAL and self.by_voice:
            await self._speak(visible_draft(self.text), finished=True)
            self.spoken_whole = bool(self.said) and not self.hushed

    async def _speak(self, shown: str, finished: bool) -> None:
        """Say the sentences finished since the last time, while the text stays speakable."""
        from app.agent_engine.reply.spoken import plain_words, readable_aloud
        from app.core.guardrails import OutputGuardrail
        from app.voice.links import without_links

        if self.hushed:
            return
        if not readable_aloud(shown) or len(shown) > LIVE_MAX_CHARS:
            # Code, a list, a table, a formula or a very long text: the
            # spoken version at the end says it instead.
            await self.hush()
            return
        rest = shown[self._said_upto :]
        sentences = [match for match in _FINISHED.finditer(rest)]
        end = sentences[-1].end() if sentences else 0
        pieces = [match.group(0) for match in sentences]
        if finished and rest[end:].strip():
            pieces.append(rest[end:].strip())
            end = len(rest)
        self._said_upto += end
        for piece in pieces:
            # A link is never said (1.0.3): a sentence that was only a link says nothing.
            sentence = plain_words(without_links(OutputGuardrail.validate(piece)))
            if sentence:
                self.said.append(sentence)
                await self._publish("answer.speak", {"text": sentence, "index": len(self.said) - 1})

    async def hush(self) -> None:
        """Stop the live voice: what follows is not said as it is written."""
        if not self.hushed:
            self.hushed = True
            if self.said:
                await self._publish("answer.hush", {})

    async def reset(self) -> None:
        """The text so far was not the answer: the Nucleo clears the draft."""
        had_text = bool(self.text or self.published)
        self.text = ""
        self.published = ""
        # The words said were not the answer: the voice stops with the draft.
        self.said = []
        self.hushed = False
        self._said_upto = 0
        # The whole answer was said while it was written: the Nucleo does
        # not say it again at the end.
        self.spoken_whole = False
        if had_text:
            await self._publish("answer.reset", {})


def current_draft() -> Optional[DraftStream]:
    """The draft of the command being answered in this task, if any."""
    return _current.get()


@contextmanager
def streaming_answer(draft: Optional[DraftStream]) -> Iterator[Optional[DraftStream]]:
    """Answer with this draft open (None closes it, as for a subagent)."""
    token = _current.set(draft)
    try:
        yield draft
    finally:
        _current.reset(token)


__all__ = [
    "DRAFT_INTERVAL",
    "FINAL",
    "PROCESSING",
    "REFINING",
    "STATES",
    "DraftStream",
    "current_draft",
    "streaming_answer",
]
