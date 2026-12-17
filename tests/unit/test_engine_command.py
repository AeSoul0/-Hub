"""
@file tests/unit/test_engine_command.py
@description AgentEngine.execute with a typed Command (PR 2 of the
architecture plan, in place of the facade app/runtime/aurora.py and its
message dictionary): the authenticated Principal and its workspace reach the
runtime unchanged, and a command without them fails closed.
"""

from typing import Any
from unittest.mock import AsyncMock

import pytest

from app.agent_engine.application import AgentEngine
from app.agent_engine.command import Command, EngineResult
from app.core.security import Principal, RoleEnum

OWNER = Principal(id="user-1", role=RoleEnum.USER, workspace_id="workspace-1")


def _engine(result: Any = "native result") -> AgentEngine:
    engine = AgentEngine()
    engine.runtime.execute_task = AsyncMock(return_value=result)  # type: ignore[method-assign]
    return engine


async def test_execute_runs_the_native_runtime_with_the_principal() -> None:
    engine = _engine()

    outcome = await engine.execute(Command(text="hello", session_id="session-1", principal=OWNER, run_id="run-1"))

    assert outcome == EngineResult(result="native result", run_id="run-1")
    assert outcome.text == "native result"
    kwargs = engine.runtime.execute_task.await_args.kwargs  # type: ignore[attr-defined]
    assert kwargs["principal"] is OWNER
    assert kwargs["workspace_id"] == "workspace-1"
    assert kwargs["session_id"] == "session-1"
    assert kwargs["run_id"] == "run-1"
    assert kwargs["task"] == {"description": "hello", "input_channel": "text"}


async def test_the_task_keeps_what_the_command_chose() -> None:
    engine = _engine()
    attachment = {"name": "a.txt", "kind": "text", "text": "x"}

    await engine.execute(
        Command(
            text="check it",
            session_id="s",
            principal=OWNER,
            input_channel="voice",
            role="research",
            attachments=[attachment],  # type: ignore[list-item]
            retry_of="run-0",
            recovery={"mode": "retry", "evidence": "e"},
        )
    )

    task = engine.runtime.execute_task.await_args.kwargs["task"]  # type: ignore[attr-defined]
    assert task["input_channel"] == "voice"
    assert task["role"] == "research"
    assert task["attachments"] == [attachment]
    assert task["retry_of"] == "run-0"
    assert task["recovery"] == {"mode": "retry", "evidence": "e"}


@pytest.mark.parametrize(
    ("principal", "session_id", "text", "message"),
    [
        ("invalid", "s", "hello", "valid Principal"),
        (Principal(id="user-1", role=RoleEnum.USER, workspace_id=""), "s", "hello", "principal workspace"),
        (OWNER, "", "hello", "session_id"),
        (OWNER, "s", "   ", "non-empty task"),
    ],
)
async def test_a_command_without_identity_or_task_fails_closed(
    principal: Any, session_id: str, text: str, message: str
) -> None:
    engine = _engine()

    with pytest.raises(ValueError, match=message):
        await engine.execute(Command(text=text, session_id=session_id, principal=principal))

    engine.runtime.execute_task.assert_not_awaited()  # type: ignore[attr-defined]


async def test_an_unknown_role_is_refused_before_the_runtime() -> None:
    engine = _engine()

    with pytest.raises(ValueError):
        await engine.execute(Command(text="hello", session_id="s", principal=OWNER, role="critic"))

    engine.runtime.execute_task.assert_not_awaited()  # type: ignore[attr-defined]


async def test_run_gives_each_task_its_own_run_id() -> None:
    engine = _engine("ok")

    first = await engine.run("s", "one", OWNER)
    second = await engine.run("s", "two", OWNER)

    assert first.text == "ok"
    assert first.run_id and second.run_id and first.run_id != second.run_id
    assert first.run_id.startswith("run_")


def test_an_empty_result_reads_as_empty_text() -> None:
    assert EngineResult(result=None).text == ""
