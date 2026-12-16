"""
@file backend/app/agent_engine/planning/plan_estimate.py
@description The estimate of a long task (Z4, ADR-054): what its plan will
cost and how long it will take, shown with the plan, and the confirmation
asked before starting when it goes over a limit set in IMPOSTAZIONI.

The estimate comes from the run itself, when the model writes its first
plan: by then it has made its first model calls, so the cost and the time
of one call are known for this task, this model and this context. Each step
of the plan takes about CALLS_PER_STEP more calls (the work, and the mark
of the step), the answer and the Critic's check add FINAL_CALLS, and the
context grows as the steps add their results (CONTEXT_GROWTH). It is a
rough figure, said as one ("about"), never a limit: the run's own limits
(cost, active time) stay what stops it.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from app.contracts.errors import RunCancelledError
from app.core.runtime_config import config_value

CALLS_PER_STEP = 2
FINAL_CALLS = 2
CONTEXT_GROWTH = 1.5
# The time of a call when the run has not measured any yet.
DEFAULT_CALL_SECONDS = 8.0

COST_SETTING = "AEHUB_PLAN_CONFIRM_COST"
MINUTES_SETTING = "AEHUB_PLAN_CONFIRM_MINUTES"

PLAN_TOOL = "plan_steps"


def estimate_plan(steps: int, usage: Dict[str, Any], active_seconds: float) -> Dict[str, Any]:
    """
    The whole run's cost (USD) and time (seconds), the part already spent
    included, for a plan of `steps` steps.
    """
    calls = max(int(usage.get("model_calls") or 0), 1)
    spent = float(usage.get("cost") or 0.0)
    elapsed = max(float(active_seconds or 0.0), 0.0)
    per_call_cost = spent / calls
    per_call_seconds = elapsed / calls if elapsed > 0 else DEFAULT_CALL_SECONDS
    remaining = (max(steps, 0) * CALLS_PER_STEP + FINAL_CALLS) * CONTEXT_GROWTH

    return {
        "cost_usd": round(spent + remaining * per_call_cost, 4),
        "seconds": round(elapsed + remaining * per_call_seconds, 1),
        "steps": int(steps),
    }


def _limit(name: str, default: str) -> float:
    try:
        return max(float(config_value(name, default) or 0.0), 0.0)
    except ValueError:
        return 0.0


def confirmation_limits() -> Dict[str, float]:
    """The limits over which a plan is confirmed first; 0 turns one off."""
    return {
        "cost_usd": _limit(COST_SETTING, "0.5"),
        "seconds": _limit(MINUTES_SETTING, "10") * 60,
    }


def over_limit(estimate: Optional[Dict[str, Any]]) -> bool:
    """Whether this estimate needs the user's yes before the plan starts."""
    if not estimate:
        return False
    limits = confirmation_limits()
    return any(
        limits[key] > 0 and float(estimate.get(key) or 0.0) > limits[key]
        for key in ("cost_usd", "seconds")
    )


def not_confirmed() -> RunCancelledError:
    """Why a run ends when the user says no to its estimate."""
    return RunCancelledError(
        "The plan was not confirmed: its estimate is over the limits set in Settings."
    )


__all__ = [
    "COST_SETTING",
    "MINUTES_SETTING",
    "PLAN_TOOL",
    "confirmation_limits",
    "estimate_plan",
    "not_confirmed",
    "over_limit",
]
