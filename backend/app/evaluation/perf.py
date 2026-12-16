"""
@file backend/app/evaluation/perf.py
@description Performance measure of ÆHub (Z9, ADR-076): RAM, CPU and the
times of Z1 (ADR-048), with one command.

Offline (the CI, any PC): the real agent engine (runtime, Tool Gateway,
guardrails, Critic, audit, memory) on an in-memory database, with a scripted
model that answers at once. What it measures is ÆHub's own time, the part
ÆHub controls; the model's time comes on top of it on the PC.
- each class of Z1, several times in a row: simple (an answer), tools (one
  tool), agentic (a plan of three steps with a tool), and instant commands;
- under load: 10 commands at the same time;
- the process's memory (RSS) and CPU time.

The gate fails when ÆHub's own time breaks a promise of Z1 (the 95th
percentile, alone and under load), or when the memory is over its ceiling.
"""

from __future__ import annotations

import asyncio
import json
import statistics
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

# Z1's promises (ADR-048), in seconds: with a model that answers at once,
# a whole command must fit in the first-sign promise of its class.
PROMISES = {"instant": 0.3, "simple": 1.5, "tools": 2.0, "agentic": 5.0}
# Alone, ÆHub may take at most this share of a promise: the rest is the
# model's. An instant command has no model: all of it.
OWN_SHARE = 0.2
CONCURRENT = 10
REPEAT = 12
# The backend process after the measure (Python, the engine, the skills,
# the hash embedder): ceiling and growth over the measure.
RSS_CEILING_MB = 700.0
RSS_GROWTH_MB = 120.0

STEPS: Dict[str, Dict[str, Any]] = {
    "simple": {"task": "Say hello.", "script": [{"text": "Hello!"}]},
    "tools": {
        "task": "What's the weather in London right now?",
        "script": [
            {"call": "get_weather", "args": {"city": "London"}},
            {"text": "In London it is 14°C."},
        ],
    },
    "agentic": {
        "task": "Plan the trip: weather in London, the capital of Italy, then a summary.",
        "script": [
            {
                "call": "plan_steps",
                "args": {"steps": ["Weather in London", "Capital of Italy", "Summary"]},
            },
            {"call": "get_weather", "args": {"city": "London"}},
            {"call": "plan_step", "args": {"step": 1, "status": "done"}},
            {"call": "lookup_capital", "args": {"country": "Italy"}},
            {"call": "plan_step", "args": {"step": 2, "status": "done"}},
            {"call": "plan_step", "args": {"step": 3, "status": "done"}},
            {"text": "London: 14°C. The capital of Italy is Rome."},
        ],
    },
}
INSTANT = ("metti un timer di 5 minuti", "set a timer for 2 minutes")


def _percentile(values: Sequence[float], share: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = min(len(ordered) - 1, max(0, round(share * (len(ordered) - 1))))
    return ordered[index]


def _summary(values: Sequence[float]) -> Dict[str, float]:
    return {
        "count": len(values),
        "median": round(statistics.median(values), 4) if values else 0.0,
        "p95": round(_percentile(values, 0.95), 4),
        "max": round(max(values), 4) if values else 0.0,
    }


async def _timed_run(step: Dict[str, Any]) -> float:
    from app.evaluation.engine import _run_step

    started = time.perf_counter()
    outcome = await _run_step(step, f"perf-{uuid.uuid4().hex[:8]}", live=False)
    elapsed = time.perf_counter() - started
    if outcome.get("status") != "COMPLETED":
        raise RuntimeError(
            f"The {step['task']!r} run ended {outcome.get('status')}: {outcome.get('error')}"
        )
    return elapsed


async def _instant(sentence: str) -> float:
    from app.evaluation.engine import _principal
    from app.instant import reminders
    from app.instant.runner import try_instant

    principal = _principal()
    started = time.perf_counter()
    reply = await try_instant(sentence, principal, f"perf-{uuid.uuid4().hex[:8]}", "text")
    elapsed = time.perf_counter() - started
    if not reply or not reply.get("success"):
        raise RuntimeError(f"{sentence!r} did not complete as an instant command.")
    # The timer is set, then removed: past MAX_PENDING waiting, every later
    # timer would be refused, and the measure would time the refusal.
    waiting = reminders.pending(principal.workspace_id)
    if not waiting:
        raise RuntimeError(
            f"{sentence!r} answered without setting a timer: the sample would time nothing."
        )
    for reminder in waiting:
        reminders.cancel(reminder.id, principal.workspace_id)
    return elapsed


def _loaded_models() -> List[str]:
    """The local models in memory: none until a command needs one."""
    from app.memory.embeddings import loaded_embedder
    from app.voice.engines import loaded_engines

    loaded = [str(engine.get("name") or engine) for engine in loaded_engines()]
    embedder = loaded_embedder()
    if embedder is not None:
        loaded.append(str(embedder.get("name") or "embedder"))
    return loaded


async def _measure(repeat: int, concurrent: int) -> Dict[str, Any]:
    alone: Dict[str, List[float]] = {name: [] for name in PROMISES}
    # Cold: the first command of a fresh engine (imports, the skill index,
    # the first database session), then whether a local model was loaded.
    first = await _timed_run(STEPS["simple"])
    cold = {
        "first_command_seconds": round(first, 4),
        "done_at": time.time(),
        "models_loaded": _loaded_models(),
    }
    # One run of each class, not measured: its first time pays for loading
    # its own path (the tools, the plan), which the cold start already
    # counts; with few repeats that one sample would be the 95th percentile.
    for name, step in STEPS.items():
        if name != "simple":
            await _timed_run(step)
    await _instant(INSTANT[0])
    for _ in range(repeat):
        for name, step in STEPS.items():
            alone[name].append(await _timed_run(step))
        for sentence in INSTANT:
            alone["instant"].append(await _instant(sentence))

    # Under load: the classes mixed, all at the same time.
    names = [list(STEPS)[index % len(STEPS)] for index in range(concurrent)]
    started = time.perf_counter()
    loaded = await asyncio.gather(*(_timed_run(STEPS[name]) for name in names))
    wall = time.perf_counter() - started
    under_load: Dict[str, List[float]] = {}
    for name, seconds in zip(names, loaded, strict=True):
        under_load.setdefault(name, []).append(seconds)

    return {
        "cold": cold,
        "alone": {name: _summary(values) for name, values in alone.items()},
        "under_load": {
            "commands": concurrent,
            "wall_seconds": round(wall, 4),
            "classes": {name: _summary(values) for name, values in under_load.items()},
        },
    }


def run_bench(repeat: int = REPEAT, concurrent: int = CONCURRENT) -> Dict[str, Any]:
    import psutil

    from app.evaluation.engine import eval_environment
    from app.evaluation.tools import EvalSkill
    from app.skills.plan_skill import PlanSkill
    from app.skills.system_skill import SystemSkill

    process = psutil.Process()
    rss_before = process.memory_info().rss
    cpu_before = process.cpu_times()
    started = time.perf_counter()

    from app.evaluation.engine import _principal
    from app.instant import reminders

    with eval_environment(
        EvalSkill({}), extra_skills=[PlanSkill(), SystemSkill()], concurrent=True
    ):
        times = asyncio.run(_measure(repeat, concurrent))
        # Read inside the measure's own database, which goes with it.
        timers_left = len(reminders.pending(_principal().workspace_id))

    cpu_after = process.cpu_times()
    rss_after = process.memory_info().rss
    # The measured commands, plus the warm-ups (one per class but simple, one instant).
    commands = repeat * (len(STEPS) + len(INSTANT)) + concurrent + len(STEPS)
    cpu = (cpu_after.user - cpu_before.user) + (cpu_after.system - cpu_before.system)
    cold = times.pop("cold")
    # From the start of the process (Python, the imports, the skills) to the
    # end of its first command.
    cold["from_process_start_seconds"] = round(cold.pop("done_at") - process.create_time(), 3)
    return {
        "mode": "offline",
        "promises": PROMISES,
        "own_budgets": {name: own_budget(name) for name in PROMISES},
        "cold_start": cold,
        "times": times,
        "memory": {
            "rss_mb": round(rss_after / 2**20, 1),
            "growth_mb": round((rss_after - rss_before) / 2**20, 1),
            "ceiling_mb": RSS_CEILING_MB,
        },
        # Every timer the measure set is gone: none fills the owner's places.
        "timers_left": timers_left,
        "cpu": {
            "seconds": round(cpu, 3),
            "per_command_ms": round(1000 * cpu / commands, 2),
            "wall_seconds": round(time.perf_counter() - started, 3),
        },
    }


def own_budget(name: str) -> float:
    """ÆHub's own share of a class's promise."""
    return PROMISES[name] if name == "instant" else round(PROMISES[name] * OWN_SHARE, 3)


def verdict(report: Dict[str, Any]) -> List[str]:
    problems: List[str] = []
    for name in PROMISES:
        p95 = report["times"]["alone"][name]["p95"]
        if p95 > own_budget(name):
            problems.append(
                f"{name}: ÆHub's own time {p95} s (95th percentile) is over its share of the promise, {own_budget(name)} s"
            )
    cold = report["cold_start"]
    if cold["first_command_seconds"] > PROMISES["simple"]:
        problems.append(
            f"the first command after start took {cold['first_command_seconds']} s, over {PROMISES['simple']} s"
        )
    if cold["models_loaded"]:
        problems.append(f"local models loaded without being needed: {cold['models_loaded']}")
    for name, summary in report["times"]["under_load"]["classes"].items():
        if summary["max"] > PROMISES[name]:
            problems.append(
                f"{name} under load: {summary['max']} s with {CONCURRENT} commands together, over {PROMISES[name]} s"
            )
    memory = report["memory"]
    if memory["rss_mb"] > RSS_CEILING_MB:
        problems.append(f"memory {memory['rss_mb']} MB over the ceiling of {RSS_CEILING_MB} MB")
    if memory["growth_mb"] > RSS_GROWTH_MB:
        problems.append(
            f"memory grew {memory['growth_mb']} MB during the measure (at most {RSS_GROWTH_MB} MB)"
        )
    return problems


def format_report(report: Dict[str, Any]) -> str:
    cold = report["cold_start"]
    lines = [
        f"ÆHub performance ({report['mode']})",
        "",
        (
            f"  cold start: first command {cold['first_command_seconds']} s, "
            f"{cold['from_process_start_seconds']} s from the start of the process; "
            f"local models loaded: {', '.join(cold['models_loaded']) or 'none'}"
        ),
        "",
        "  class      median    p95     ÆHub's share  promise",
    ]
    for name, summary in report["times"]["alone"].items():
        lines.append(
            f"  {name:<9} {summary['median']:>7.3f}s {summary['p95']:>7.3f}s  {own_budget(name):>8.2f}s  {PROMISES[name]:>6.1f}s"
        )
    load = report["times"]["under_load"]
    lines.append("")
    lines.append(f"  {load['commands']} commands together: {load['wall_seconds']} s in all")
    for name, summary in load["classes"].items():
        lines.append(f"  {name:<9} slowest {summary['max']:.3f}s  (promise {PROMISES[name]}s)")
    memory, cpu = report["memory"], report["cpu"]
    lines += [
        "",
        f"  memory    {memory['rss_mb']} MB (grew {memory['growth_mb']} MB; ceiling {memory['ceiling_mb']} MB)",
        f"  CPU       {cpu['seconds']} s, {cpu['per_command_ms']} ms per command",
    ]
    return "\n".join(lines)


def run(argv: Optional[Sequence[str]] = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="ÆHub performance: RAM, CPU and the times of Z1.")
    parser.add_argument(
        "--repeat", type=int, default=REPEAT, help="runs of each class, one after the other"
    )
    parser.add_argument(
        "--concurrent", type=int, default=CONCURRENT, help="commands at the same time under load"
    )
    parser.add_argument("--report", type=Path, help="write the JSON report here")
    args = parser.parse_args(argv)

    report = run_bench(repeat=args.repeat, concurrent=args.concurrent)
    print(format_report(report))
    if args.report:
        args.report.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    problems = verdict(report)
    for problem in problems:
        print(f"\nFAILED: {problem}")
    return 1 if problems else 0
