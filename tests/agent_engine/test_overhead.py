"""
@file tests/agent_engine/test_overhead.py
@description Z1 (ADR-048): the time ÆHub itself adds to a command.

The real engine (loop, Tool Gateway, guardrails, Critic, Context Manager,
memory) runs on the evaluation environment: an in-memory database and
deterministic tools. The model is the suite's scripted one, made to take a
fixed time per request, as a provider would. What ÆHub adds is the whole
command minus the model and the tools:
- under 0.4 s per model request, for a simple answer and for one with a tool;
- a slow command does not slow down one sent while it runs.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Dict, List
from unittest.mock import AsyncMock

import pytest

from app.agent_engine import timings
from app.agent_engine.application import AgentEngine
from app.agents import orchestrator
from app.agents.command import respond
from app.core.security import Principal, RoleEnum
from app.evaluation.engine import CRITIC_MODEL, WORKER_MODEL, _fake_secrets, eval_environment
from app.evaluation.scripted import ScriptedModel
from app.evaluation.tools import EvalSkill

OWNER = Principal(id="eval-user", role=RoleEnum.ADMIN, workspace_id="eval-workspace")

# What a provider takes for one request here.
MODEL_SECONDS = 0.2
# What ÆHub may add for each request to the model (Roadmap 3, Z1).
OVERHEAD_PER_TURN = 0.4


class TimedModel(ScriptedModel):
    """The scripted model, taking `delay` seconds per request, timed like the real adapter."""

    def __init__(
        self, name: str, steps: List[Dict[str, Any]], delay: float = MODEL_SECONDS
    ) -> None:
        super().__init__(name, steps, _fake_secrets())
        self.delay = delay

    async def generate(self, context: Dict[str, Any]) -> Dict[str, Any]:
        asked = time.monotonic()
        try:
            await asyncio.sleep(self.delay)
            return await super().generate(context)
        finally:
            timings.model_time(time.monotonic() - asked)


@pytest.fixture
def environment(monkeypatch):
    timings.reset()
    monkeypatch.setattr(respond, "_decision_reply", AsyncMock(return_value=None))
    monkeypatch.setattr(respond, "_instant_reply", AsyncMock(return_value=None))
    with eval_environment(EvalSkill(_fake_secrets())) as env:
        yield env
    timings.reset()


async def _command(text: str, command_id: str) -> Dict[str, Any]:
    return await orchestrator.generate_ai_response(
        text,
        "",
        "",
        f"session-{command_id}",
        principal=OWNER,
        delivery="live",
        command_id=command_id,
    )


def _overhead(record: Dict[str, Any]) -> float:
    phases = record["phases"]
    return record["total"] - phases["model"] - phases["critic"] - phases["tools"]


# The models behind each engine, to count the requests a command made.
_models: Dict[int, Any] = {}


def _engine(script: List[Dict[str, Any]], delay: float = MODEL_SECONDS) -> AgentEngine:
    worker = TimedModel(WORKER_MODEL, script, delay)
    critic = TimedModel(CRITIC_MODEL, [{"decision": "ACCEPT"}] * 4, delay)
    engine = AgentEngine(model_provider=worker, checker_provider=critic)
    _models[id(engine)] = (worker, critic)
    return engine


def _requests(engine: AgentEngine) -> int:
    worker, critic = _models[id(engine)]
    return len(worker.requests) + len(critic.requests)


async def test_a_simple_answer_adds_little_to_the_model(monkeypatch, environment):
    engine = _engine([{"text": "Un checksum è un piccolo valore calcolato dai dati."}])
    monkeypatch.setattr(respond, "get_aurora_app", AsyncMock(return_value=engine))

    reply = await _command("Spiega in una frase cos'è un checksum.", "c-simple")
    assert "checksum" in reply["transcription"]

    [record] = timings.recent()
    assert record["request_class"] == "simple" and record["outcome"] == "ok"
    turns = _requests(engine)
    assert turns >= 1
    assert _overhead(record) < OVERHEAD_PER_TURN * turns, record


async def test_an_answer_with_a_tool_adds_little_to_the_model_and_the_tool(
    monkeypatch, environment
):
    engine = _engine(
        [
            {"call": "get_weather", "args": {"city": "London"}},
            {"text": "A Londra ci sono 14°C con pioggia leggera."},
        ]
    )
    monkeypatch.setattr(respond, "get_aurora_app", AsyncMock(return_value=engine))

    reply = await _command("Che tempo fa a Londra adesso?", "c-tool")
    assert "14°C" in reply["transcription"]

    [record] = timings.recent()
    assert record["request_class"] == "tools" and record["outcome"] == "ok"
    turns = _requests(engine)
    assert turns >= 2
    assert _overhead(record) < OVERHEAD_PER_TURN * turns, record
    # The first sign (the tool in use) came before the end.
    assert record["first_visible"] is not None and record["first_visible"] < record["total"]


async def test_a_slow_command_does_not_slow_down_another(monkeypatch, environment):
    slow = _engine([{"text": "Il report è pronto."}], delay=1.5)
    quick = _engine([{"text": "Sono le dieci."}], delay=0.05)
    monkeypatch.setattr(respond, "get_aurora_app", AsyncMock(side_effect=[slow, quick]))

    long_task = asyncio.ensure_future(_command("Scrivi il report delle fatture.", "c-slow"))
    await asyncio.sleep(0.1)
    started = time.monotonic()
    reply = await _command("Che ore sono?", "c-quick")
    took = time.monotonic() - started

    assert reply["transcription"] == "Sono le dieci."
    assert not long_task.done()
    assert took < 0.05 * _requests(quick) + OVERHEAD_PER_TURN * _requests(quick)
    await long_task
