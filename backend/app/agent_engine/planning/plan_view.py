"""
@file backend/app/agent_engine/planning/plan_view.py
@description A run's plan as the model reads it (ADR-047, ADR-081): one line
per step with its state, and the step to go on with. Pure, so the Context
Manager shows the plan without importing the plan skill; the skill writes
the plan and uses the same view.
"""

from __future__ import annotations

from typing import Any, Dict

STATUSES = ("pending", "doing", "done", "failed", "skipped")
# A step in one of these is finished: the plan goes on with the next.
FINISHED = ("done", "skipped")


def render(plan: Dict[str, Any]) -> str:
    """The plan as the model reads it: one line per step, with its state."""
    lines = []
    for number, step in enumerate(plan.get("steps") or [], start=1):
        note = f" — {step['note']}" if step.get("note") else ""
        lines.append(f"{number}. [{step.get('status', 'pending')}] {step.get('text', '')}{note}")
    pending = next_step(plan)
    if pending:
        lines.append(f"Go on with step {pending}.")
    elif lines:
        lines.append("Every step is finished: give the final answer.")
    return "\n".join(lines)


def next_step(plan: Dict[str, Any]) -> int:
    """The number of the first step not finished, or 0."""
    for number, step in enumerate(plan.get("steps") or [], start=1):
        if step.get("status") not in FINISHED:
            return number
    return 0


__all__ = ["FINISHED", "STATUSES", "next_step", "render"]
