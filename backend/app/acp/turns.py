"""
@file backend/app/acp/turns.py
@description One ACP prompt turn (ADR-098): the command sent to ÆHub, the
live events of its run turned into `session/update`s, the approvals asked as
permission requests, and the stop reason that ends it.

A turn ends when the conversation has its answer:

- the reply of the command, when the run finished within the request;
- `answer.final` or `answer.failed` with the turn's command id, when the
  request stopped waiting first (ADR-050);
- `run.resumed` of the turn's run, after an approval. A run can park again
  on the next approval: the turn goes on until it has an answer.

The answer is streamed only while its draft is `final` (ADR-079): text in
`processing` or `refining` may still change, and an editor cannot take back
what it was sent. What the final reply adds to the streamed text is sent at
the end; a reply that differs from it is sent whole, as a new message.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from app.acp import permissions
from app.acp.backend import Aehub, BackendError

logger = logging.getLogger(__name__)

Notify = Callable[[dict[str, Any]], Awaitable[None]]
Ask = Callable[[dict[str, Any]], Awaitable[Any]]

# plan_view.STATUSES -> ACP PlanEntryStatus.
_PLAN_STATUS = {
    "pending": "pending",
    "doing": "in_progress",
    "done": "completed",
    "failed": "completed",
    "skipped": "completed",
}


def reply_text(result: Any) -> str | None:
    """The answer in a resumed run's result, as the Nucleo reads it (engine.ts)."""
    if isinstance(result, str):
        return result or None
    if not isinstance(result, dict):
        return None
    if isinstance(result.get("result"), str) and result["result"]:
        return str(result["result"])
    messages = result.get("messages")
    if isinstance(messages, list) and messages:
        last = messages[-1]
        content = (
            last
            if isinstance(last, str)
            else last.get("content")
            if isinstance(last, dict)
            else None
        )
        if isinstance(content, str) and content:
            return content
    return None


class Turn:
    """A prompt of one session, from `session/prompt` to its stop reason."""

    def __init__(
        self,
        session_id: str,
        backend: Aehub,
        notify: Notify,
        ask_permission: Ask,
        language: str,
    ) -> None:
        self.session_id = session_id
        self.command_id = uuid.uuid4().hex
        self._backend = backend
        self._notify = notify
        self._ask_permission = ask_permission
        self._language = language
        self.runs: set[str] = set()
        self.cancelled = False
        self._done: asyncio.Future[str] = asyncio.get_running_loop().create_future()
        self._streamed = ""
        self._message = 0
        self._calls = 0
        # Open tool calls by tool name, oldest first; a parked one is reused
        # when the approved call is replayed.
        self._open: dict[str, list[str]] = {}
        self._parked: dict[str, str] = {}
        self._approvals: set[str] = set()
        self._asking: set[asyncio.Task[None]] = set()

    # -------------------------------------------------------------- helpers

    def owns_session(self, backend_session: Any) -> bool:
        """Whether an ÆHub session id ("<principal>~<conversation>") is this conversation's."""
        return isinstance(backend_session, str) and backend_session.endswith(f"~{self.session_id}")

    async def _update(self, update: dict[str, Any]) -> None:
        await self._notify({"sessionId": self.session_id, "update": update})

    async def say(self, text: str) -> None:
        """A whole message of Aurora's."""
        if text:
            self._message += 1
            self._streamed = ""
            await self._chunk(text)

    async def _chunk(self, text: str) -> None:
        await self._update(
            {
                "sessionUpdate": "agent_message_chunk",
                "messageId": f"{self.command_id}-{self._message}",
                "content": {"type": "text", "text": text},
            }
        )

    def finish(self, stop_reason: str) -> None:
        if not self._done.done():
            self._done.set_result("cancelled" if self.cancelled else stop_reason)

    # ------------------------------------------------------------- the turn

    async def run(self, text: str, attachments: list[tuple[str, bytes, str]]) -> str:
        try:
            reply = await self._backend.ask(text, self.session_id, self.command_id, attachments)
        except BackendError as error:
            if self.cancelled:
                return "cancelled"
            await self.say(str(error))
            return "end_turn"
        await self._on_reply(reply)
        try:
            return await self._done
        finally:
            for task in list(self._asking):
                task.cancel()

    async def _final_text(self, text: str) -> None:
        """The answer: what the stream has not shown yet, or all of it."""
        if self._streamed and text.startswith(self._streamed):
            rest = text[len(self._streamed) :]
            if rest:
                await self._chunk(rest)
            self._streamed = text
        elif text:
            await self.say(text)

    async def _on_reply(self, reply: dict[str, Any]) -> None:
        run_id = reply.get("run_id")
        if isinstance(run_id, str) and run_id:
            self.runs.add(run_id)
        if reply.get("working"):
            return  # The answer follows as answer.final.
        text = str(reply.get("transcription") or "")
        if reply.get("stopped"):
            await self._final_text(text)
            self.finish("cancelled")
            return
        if reply.get("awaiting_approval"):
            # The question is ÆHub's; the editor gets its own permission request.
            await self._check_approvals()
            return
        await self._final_text(text)
        self.finish("end_turn")

    async def cancel(self) -> None:
        """`session/cancel`: stop the turn's runs; a parked one has its approval denied."""
        self.cancelled = True
        for task in list(self._asking):
            task.cancel()
        for run_id in list(self.runs):
            try:
                await self._backend.cancel_run(run_id)
            except BackendError as error:
                logger.warning("Run %s not stopped: %s", run_id, error)
        if self.runs:
            # The reply or the resume will say how it ended; it cannot take long.
            asyncio.get_running_loop().call_later(10, self.finish, "cancelled")
        else:
            self.finish("cancelled")

    # ---------------------------------------------------------- approvals

    async def _check_approvals(self) -> None:
        try:
            pending = await self._backend.pending_approvals()
        except BackendError as error:
            await self.say(str(error))
            return
        for approval in pending:
            approval_id = approval.get("id")
            if (
                isinstance(approval_id, str)
                and approval_id not in self._approvals
                and self.owns_session(approval.get("session_id"))
            ):
                self._approvals.add(approval_id)
                run_id = approval.get("run_id")
                if isinstance(run_id, str) and run_id:
                    self.runs.add(run_id)
                task = asyncio.ensure_future(self._decide(approval))
                self._asking.add(task)
                task.add_done_callback(self._asking.discard)

    async def _decide(self, approval: dict[str, Any]) -> None:
        if self.cancelled:
            return
        if not permissions.can_ask_here(approval):
            await self.say(permissions.elsewhere(approval, self._language))
            return
        tool = str(approval.get("tool") or "")
        call_id = self._parked.get(tool) or self._new_call(tool)
        self._parked[tool] = call_id
        request = permissions.permission_request(self.session_id, call_id, approval, self._language)
        try:
            answer = await self._ask_permission(request)
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 - an editor that cannot answer has said no
            logger.warning("Permission request not answered: %s", error)
            answer = None
        decision, cancelled = permissions.decision_of(answer)
        if cancelled:
            self.cancelled = True
        try:
            recorded = await self._backend.decide(str(approval["id"]), decision)
        except BackendError as error:
            await self.say(str(error))
            self.finish("end_turn")
            return
        if not recorded:
            # Already decided in ÆHub, or expired: the run's resume says the rest.
            logger.info("Approval %s was already closed.", approval["id"])
        if decision == "deny":
            self._parked.pop(tool, None)
            await self._close_call(tool, "failed")

    # ---------------------------------------------------------- tool calls

    def _new_call(self, tool: str) -> str:
        self._calls += 1
        call_id = f"{self.command_id}-call-{self._calls}"
        self._open.setdefault(tool, []).append(call_id)
        return call_id

    async def _close_call(self, tool: str, status: str) -> None:
        calls = self._open.get(tool) or []
        if calls:
            call_id = calls.pop(0)
            if self._parked.get(tool) == call_id:
                self._parked.pop(tool, None)
            await self._update(
                {"sessionUpdate": "tool_call_update", "toolCallId": call_id, "status": status}
            )

    async def _on_engine_event(self, event: dict[str, Any]) -> None:
        kind = event.get("event_type")
        run_id = event.get("run_id")
        if kind == "run.started" and not event.get("parent_run_id") and isinstance(run_id, str):
            self.runs.add(run_id)
            return
        if run_id not in self.runs:
            return
        tool = str(event.get("tool") or "")
        found = event.get("details")
        details: dict[str, Any] = found if isinstance(found, dict) else {}
        if kind == "tool.proposed" and tool:
            parked = self._parked.pop(tool, None)
            if parked:
                await self._update(
                    {
                        "sessionUpdate": "tool_call_update",
                        "toolCallId": parked,
                        "status": "in_progress",
                    }
                )
                return
            call_id = self._new_call(tool)
            await self._update(
                {
                    "sessionUpdate": "tool_call",
                    "toolCallId": call_id,
                    "title": tool,
                    "kind": permissions.tool_kind(tool),
                    "status": "in_progress",
                }
            )
        elif kind == "tool.approval_required" and tool:
            calls = self._open.get(tool) or []
            if calls:
                self._parked[tool] = calls[-1]
                await self._update(
                    {
                        "sessionUpdate": "tool_call_update",
                        "toolCallId": calls[-1],
                        "status": "pending",
                    }
                )
        elif kind == "tool.completed" and tool:
            await self._close_call(tool, "completed" if details.get("succeeded") else "failed")
        elif kind == "plan.updated":
            await self._plan(details.get("steps"))

    async def _plan(self, steps: Any) -> None:
        if not isinstance(steps, list):
            return
        entries = [
            {
                "content": str(step.get("text") or ""),
                "priority": "medium",
                "status": _PLAN_STATUS.get(str(step.get("status")), "pending"),
            }
            for step in steps
            if isinstance(step, dict)
        ]
        await self._update({"sessionUpdate": "plan", "entries": entries})

    # -------------------------------------------------------------- events

    async def on_event(self, event_type: str, data: dict[str, Any]) -> None:
        """One live event of the workspace; what is not this turn's is ignored."""
        if self._done.done():
            return
        if event_type == "engine.event":
            if self.owns_session(data.get("session_id")):
                await self._on_engine_event(data)
            return
        if data.get("command_id") == self.command_id:
            await self._on_command_event(event_type, data)
            return
        run_id = data.get("run_id")
        if event_type == "approval.requested" and (run_id in self.runs or not self.runs):
            await self._check_approvals()
        elif event_type == "run.resumed" and run_id in self.runs:
            await self._on_resumed(data)

    async def _on_command_event(self, event_type: str, data: dict[str, Any]) -> None:
        if event_type == "answer.delta":
            text = data.get("text")
            if (
                data.get("state") == "final"
                and isinstance(text, str)
                and text.startswith(self._streamed)
            ):
                rest = text[len(self._streamed) :]
                if rest:
                    if not self._streamed:
                        self._message += 1
                    self._streamed = text
                    await self._chunk(rest)
        elif event_type == "answer.final":
            reply = data.get("reply")
            await self._on_reply(reply if isinstance(reply, dict) else {})
        elif event_type == "answer.failed":
            await self.say(str(data.get("detail") or ""))
            self.finish("end_turn")

    async def _on_resumed(self, data: dict[str, Any]) -> None:
        if isinstance(data.get("error"), str):
            await self.say(str(data["error"]))
            self.finish("end_turn")
            return
        result = data.get("result")
        status = result.get("status") if isinstance(result, dict) else None
        if status == "WAITING_APPROVAL":
            await self._check_approvals()
            return
        if status == "DENIED":
            self.finish("end_turn")
            return
        text = reply_text(result)
        if text:
            await self._final_text(text)
        self.finish("end_turn")

    async def on_restart(self) -> None:
        """ÆHub started again: the run stopped with the previous process (ADR-053)."""
        await self.say(
            "ÆHub si è riavviato e il comando si è fermato."
            if self._language == "it"
            else "ÆHub restarted and the command stopped."
        )
        self.finish("end_turn")


__all__ = ["Turn", "reply_text"]
