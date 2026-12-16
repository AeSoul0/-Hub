"""
@file backend/app/api/run_shapes.py
@description The bodies of the /api/runs and /api/approvals routes (Z3,
ADR-050): what the Nucleo, RUN and APPROVAZIONI read about runs, their
limits, their plan, their history and their approvals.

Where the engine keeps free-form data (the task, the result, the raw usage
with its model calls, the details of an event) the field stays an object:
the engine, not the API, gives it its shape.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from app.api.audit import AuditEntry
from app.api.shapes import Shape


class RunUsage(Shape):
    """The run totals the per-run limits apply to (F2)."""

    cost: float
    total_tokens: int
    model_calls: int
    tool_calls: int
    failed_tool_calls: int
    files_modified: int
    active_seconds: float
    # Delegation (F8): subagents started and what they cost the run.
    subagents: int
    subagent_cost: float


class RunLimitsView(Shape):
    """The per-run limits; 0 turns one off."""

    max_run_cost: float
    max_run_seconds: float
    max_failed_tool_calls: int
    max_files_modified: int
    max_subagents: int
    monthly_budget: float


class PlanStep(Shape):
    """One step of a run's plan (N7)."""

    text: str
    status: Literal["pending", "doing", "done", "failed", "skipped"]
    note: str


class PlanEstimate(Shape):
    """What a long task will cost and take, the part already spent included (Z4)."""

    cost_usd: float
    seconds: float
    steps: int


class LiveRun(Shape):
    run_id: str
    parent_run_id: Optional[str]
    session_id: str
    principal_id: str
    role: Optional[str]
    status: Optional[str]
    task: Optional[str]
    plan: List[PlanStep]
    # Written with the first plan of a long task (Z4).
    estimate: Optional[PlanEstimate]
    started_at: str
    cancelling: bool
    usage: RunUsage


class LiveView(Shape):
    halted: bool
    halt_reason: Optional[str]
    limits: RunLimitsView
    runs: List[LiveRun]


class RunCancelled(Shape):
    run_id: str
    status: Literal["cancelled", "cancelling"]


class StoppedAll(Shape):
    halted: Literal[True]
    cancelled_runs: int


class Resumed(Shape):
    halted: Literal[False]


class FailedToolCalls(Shape):
    total: int
    by_tool: Dict[str, int]


class Budget(Shape):
    period: str
    # None when the spend ledger could not be read.
    month_spent: Optional[float]
    monthly_budget: float
    max_run_cost: float


class StatsRun(Shape):
    run_id: str
    session_id: str
    status: str
    created_at: Optional[str]
    model_calls: int
    tool_calls: int
    total_tokens: int
    cost: float


class Efficiency(Shape):
    """What ADR-087 saved over the period, measured from the runs' own usage."""

    input_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    # Share of the input read back from the provider's cache.
    cache_hit_ratio: float
    # USD saved by the cache, net of the price of writing it (estimated
    # when a model has no configured price).
    cache_saved: float
    # Runs whose context fill was measured, its average and its highest.
    runs_measured: int
    average_context_fill: float
    peak_context_fill: float
    # Runs that filled past AEHUB_CONTEXT_COMPACT_AT and compacted their conversation.
    runs_compacted: int
    compact_at: float
    # Whether the terse working style (ADR-087) is on, and the share of
    # completed runs the Critic accepted on the first answer, for short tasks
    # and for long ones (6 model calls or more).
    terse_style: bool
    short_runs: int
    short_first_try: float
    long_runs: int
    long_first_try: float


class ModelUsage(Shape):
    """What ÆHub asked of one model over the period (roadmap point 7)."""

    # From the routing, or the plan's prefix; null when no chain names it now.
    provider: Optional[str]
    model: str
    # A plan's model: it costs the plan, not tokens.
    plan: bool
    calls: int
    input_tokens: int
    total_tokens: int
    cost: float
    # False when the model has no configured price: the cost is an estimate.
    priced: bool
    last_at: Optional[str]


class RunStats(Shape):
    days: int
    inferences_per_day: Dict[str, Dict[str, int]]
    cost_by_session: Dict[str, float]
    cost_by_role: Dict[str, float]
    cost_by_model: Dict[str, float]
    runs: List[StatsRun]
    failed_tool_calls: FailedToolCalls
    cost_estimated: bool
    budget: Budget
    efficiency: Efficiency
    usage_by_model: List[ModelUsage]
    read_at: str


class HistoryRun(Shape):
    run_id: str
    parent_run_id: Optional[str]
    session_id: str
    role: str
    # The worker role chosen for the command or the subagent (F8).
    chosen_role: Optional[str]
    status: str
    task: Optional[str]
    created_at: Optional[str]
    updated_at: Optional[str]
    error: Optional[str]
    usage: RunUsage


class RunHistory(Shape):
    total: int
    limit: int
    offset: int
    runs: List[HistoryRun]


class ToolCall(Shape):
    """A tool call the engine is waiting on or has queued."""

    tool_call_id: str
    tool_name: str
    arguments: Dict[str, Any]
    approval_id: Optional[str] = None


class Observation(Shape):
    tool_call_id: Optional[str]
    tool_name: Optional[str]
    arguments: Dict[str, Any]
    trusted: bool
    succeeded: bool
    modified_file: Optional[str]
    content: str


class SubagentSummary(Shape):
    """A subagent of the run (the run tree, F8)."""

    run_id: str
    role: Optional[str]
    status: str
    task: Optional[str]
    cost: float
    created_at: Optional[str]


class RunDetail(Shape):
    run_id: str
    parent_run_id: Optional[str]
    session_id: str
    principal_id: str
    role: str
    status: str
    created_at: Optional[str]
    updated_at: Optional[str]
    # The engine's task: a description and, for a subagent, its role.
    task: Any
    plan: List[PlanStep]
    estimate: Optional[PlanEstimate]
    attempts: int
    turn: Optional[int]
    result: Any
    error: Optional[str]
    errors: List[str]
    # The raw usage of the engine, with its model calls.
    usage: Dict[str, Any]
    untrusted_context: bool
    # The tools the skill index picked for the run; None: all (F5).
    exposed_tools: Optional[List[str]]
    pending_tool_call: Optional[ToolCall]
    queued_tool_calls: List[ToolCall]
    last_feedback: Optional[str]
    observations: List[Observation]
    audit: List[AuditEntry]
    subagents: List[SubagentSummary]


class TimelineEvent(Shape):
    """One event of a run, as the flight recorder keeps it."""

    event_type: str
    run_id: str
    parent_run_id: Optional[str]
    session_id: str
    workspace_id: str
    task_id: Optional[str]
    attempt: Optional[int]
    timestamp: str
    latency: Optional[float]
    tokens: Optional[int]
    cost: Optional[float]
    model: Optional[str]
    provider: Optional[str]
    role: Optional[str]
    tool: Optional[str]
    risk: Optional[str]
    details: Dict[str, Any]


class RunTimeline(Shape):
    run_id: str
    truncated: bool
    events: List[TimelineEvent]
    limits: RunLimitsView


class ApprovalRequest(Shape):
    requires_screen: bool = False
    """A request for the owner's yes or no (raw arguments are never stored)."""

    id: str
    run_id: Optional[str]
    session_id: str
    workspace_id: str
    tool: str
    risk: str
    arguments_hash: str
    requested_by: str
    requested_at: datetime
    expires_at: datetime
    decision: Optional[str]
    decided_by: Optional[str]
    decided_at: Optional[datetime]


class PendingApproval(ApprovalRequest):
    # The parked call's arguments, when they can be read; None otherwise.
    arguments: Optional[Dict[str, Any]]
    # For a plan waiting for the yes: its estimate.
    estimate: Optional[PlanEstimate] = None


__all__ = [
    "ApprovalRequest",
    "LiveView",
    "PendingApproval",
    "PlanEstimate",
    "Resumed",
    "RunCancelled",
    "RunDetail",
    "RunHistory",
    "RunStats",
    "RunTimeline",
    "StoppedAll",
]
