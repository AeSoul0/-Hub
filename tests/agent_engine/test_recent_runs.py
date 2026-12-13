"""
@file tests/agent_engine/test_recent_runs.py
@description Authenticated run status and explicit retries through the Nucleo.
"""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import AsyncMock

from app.agent_engine.application import AgentEngine
from app.agent_engine.checker import PROVIDER_ERROR_MESSAGE
from app.agent_engine.model_input import build_input
from app.agent_engine.state.manager import AgentStateManager
from app.agent_engine.state.recent import latest_run
from app.agents.command import respond
from app.agents.command.retry import retry_latest
from app.contracts.models import AgentRun, AgentRunStatus
from app.core.clock import utc_now
from app.core.security import Principal, RoleEnum

OWNER = Principal(id="owner", workspace_id="workspace", role=RoleEnum.ADMIN)


def save_run(run_id: str, **fields) -> None:
    defaults = {
        "session_id": "original-conversation",
        "principal_id": OWNER.id,
        "workspace_id": OWNER.workspace_id,
        "status": AgentRunStatus.FAILED,
        "current_state": {"worker_context": {"task": {"description": "Find the voice model.", "role": "research"}}},
    }
    AgentStateManager.save_agent_run(AgentRun(run_id=run_id, **(defaults | fields)))


async def test_previous_run_status_comes_from_owned_backend_state(agent_infrastructure, fake_model, monkeypatch):
    save_run("previous", error=PROVIDER_ERROR_MESSAGE, created_at=utc_now() - timedelta(seconds=1))
    save_run("other-user", principal_id="different-user")
    save_run("other-workspace", workspace_id="different-workspace")
    save_run("subagent", parent_run_id="previous")
    engine = AgentEngine(
        model_provider=fake_model.adapter([fake_model.text("The latest run failed.")]),
        checker_provider=fake_model.checker([fake_model.accept()]),
    )
    generate = AsyncMock(wraps=engine.worker.model_provider.generate)
    monkeypatch.setattr(engine.worker.model_provider, "generate", generate)

    await engine.run("new-conversation", "What happened on the last run?", OWNER)

    messages = build_input(generate.await_args.args[0])
    state = next(message["content"] for message in messages if "run status from the backend" in message["content"])
    assert "previous" in state and "failed" in state and "checker provider" in state
    assert "Find the voice model" not in state


async def test_retry_uses_the_original_task_and_creates_a_new_run(agent_infrastructure, fake_model, monkeypatch):
    save_run("previous")
    engine = AgentEngine(
        model_provider=fake_model.adapter([fake_model.text("Voice model found.")]),
        checker_provider=fake_model.checker([fake_model.accept()]),
    )
    monkeypatch.setattr(respond, "get_aurora_app", AsyncMock(return_value=engine))

    reply = await respond.generate_ai_response("Retry the last run.", "", "", "current-conversation", OWNER, output="text")

    assert reply["transcription"] == "Voice model found."
    retry = AgentStateManager.load_agent_run(reply["run_id"])
    assert retry is not None and retry.status is AgentRunStatus.COMPLETED
    assert retry.session_id == "original-conversation"
    assert retry.current_state["worker_context"]["task"] == {
        "description": "Find the voice model.", "input_channel": "text", "role": "research", "retry_of": "previous",
    }
    previous = AgentStateManager.load_agent_run("previous")
    assert previous is not None and previous.status is AgentRunStatus.FAILED


async def test_retry_has_one_active_attempt_and_reports_completed_run(agent_infrastructure, monkeypatch):
    save_run("previous")
    async with retry_latest(OWNER, "en"), retry_latest(OWNER, "en") as reply:
        assert reply == "A retry is already in progress."

    save_run("completed", status=AgentRunStatus.COMPLETED)
    engine = AsyncMock()
    monkeypatch.setattr(respond, "get_aurora_app", engine)
    reply = await respond.generate_ai_response("retry", "", "", "original-conversation", OWNER, output="text")

    assert reply["transcription"] == "The latest run already completed."
    assert latest_run(OWNER.id, OWNER.workspace_id).run_id == "completed"
    engine.assert_not_awaited()
