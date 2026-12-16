"""
@file tests/agent_engine/test_usage_view.py
@description What ÆHub used of each provider and model (roadmap point 7,
the USAGE page): measured from the runs' own records, with the provider
from the routing or the plan, a price that is not configured said as such,
and the records that are odd (no model, no time, missing numbers) counted
without breaking the page.
"""

from __future__ import annotations

import json

from app.api.run_stats import usage_by_model


def _run(*calls):
    return {"usage": {"calls": list(calls)}}


def _call(model, at="2026-12-15T10:00:00+00:00", tokens=100, cost=0.01, **rest):
    return {"model": model, "at": at, "total_tokens": tokens, "input_tokens": tokens - 20, "cost": cost, **rest}


def test_each_model_once_with_its_provider_calls_tokens_cost_and_last_use(monkeypatch):
    monkeypatch.setenv("AEHUB_MODEL_ROLES", json.dumps({"architect": ["openai:gpt-5.5"], "critic": ["groq:llama"]}))
    monkeypatch.setenv("AEHUB_MODEL_PRICES", json.dumps({"gpt-5.5": {"input": 1, "output": 2}}))
    rows = usage_by_model(
        [
            _run(_call("gpt-5.5", cost=0.02), _call("groq-less", cost=0.5)),
            _run(_call("gpt-5.5", at="2026-12-15T12:00:00+00:00", cost=0.03)),
        ]
    )
    by = {row["model"]: row for row in rows}
    assert by["gpt-5.5"] == {
        "provider": "openai",
        "model": "gpt-5.5",
        "plan": False,
        "calls": 2,
        "input_tokens": 160,
        "total_tokens": 200,
        "cost": 0.05,
        "priced": True,
        "last_at": "2026-12-15T12:00:00+00:00",
    }
    # No chain names it now, and no price is configured: both said so.
    assert by["groq-less"]["provider"] is None
    assert by["groq-less"]["priced"] is False
    # Most expensive first.
    assert [row["model"] for row in rows] == ["groq-less", "gpt-5.5"]


def test_a_plan_s_model_costs_the_plan(monkeypatch):
    monkeypatch.delenv("AEHUB_MODEL_PRICES", raising=False)
    rows = usage_by_model(
        [_run(_call("chatgpt:gpt-5.5-codex", cost=0.0), _call("claude_code:claude-opus-5-5", cost=0.0))]
    )
    assert {(row["provider"], row["model"], row["plan"], row["priced"]) for row in rows} == {
        ("chatgpt", "gpt-5.5-codex", True, True),
        ("claude_code", "claude-opus-5-5", True, True),
    }


def test_odd_records_are_counted_without_breaking(monkeypatch):
    monkeypatch.setenv("AEHUB_MODEL_ROLES", "{not json")
    rows = usage_by_model(
        [
            _run({"at": None}, {"model": "x", "total_tokens": None, "cost": None}),
            {"usage": {}},
            {"usage": {"calls": None}},
        ]
    )
    by = {row["model"]: row for row in rows}
    # A call without a model is "unknown", never priced; a broken routing
    # leaves the provider unknown.
    assert by["unknown"]["priced"] is False and by["unknown"]["last_at"] is None
    assert by["x"] == {**by["x"], "calls": 1, "total_tokens": 0, "cost": 0.0, "provider": None}


def test_no_runs_no_rows():
    assert usage_by_model([]) == []
