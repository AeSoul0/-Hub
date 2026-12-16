"""
@file backend/app/agent_engine/context.py
@description ÆHub Context Manager: layered context under a token budget (M6).

Spec 4.2 splits the model context into six levels:

    L0 System          immutable constraints and safety policy (system
                       prompt and tool schemas)
    L1 Task            the goal of the current run and checker feedback
    L2 Project         stable guidelines: the user's trusted preferences
                       and rules from long-term memory
    L3 Working Set     the State Snapshot (Goal / Completed / Failed /
                       Pending) of the tool calls compacted out of L4
    L4 Recent          the most recent tool calls and their results
    L5 Historical      long-term memories recalled by hybrid retrieval

The whole request stays inside one budget (AEHUB_CONTEXT_BUDGET, default
~88k tokens, and never more than 85% of the smallest context window of the
models that answer runs: `context_window`, ADR-087). Each level has a share of it; the Recent level takes whatever
the others leave unused. Every AEHUB_SNAPSHOT_EVERY tool calls (10-20,
default 15) the older calls leave L4 and are summarized in the State
Snapshot, which is built deterministically from the observations: no model
call, no cost, and the same result on resume.

Each tool result in L4 loses its noise first (colour codes, redrawn
progress bars, repeated lines; a long one keeps its start, its problems and
its end: `output_compactor`, ADR-087), then is cut to its share.

The durable run state keeps every observation; only the model input is
compacted.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.agent_engine.model_input import observation_to_input
from app.agent_engine.planning.plan_view import render as render_plan
from app.agent_engine.render import UNTRUSTED_MEMORY_NOTICE, render_block
from app.contracts.attachments import Attachment
from app.contracts.models import Observation
from app.contracts.recovery import RECOVERY_INSTRUCTIONS, RecoveryContext
from app.core.output_compactor import compact_output
from app.core.runtime_config import config_value

LEVELS = ("L0", "L1", "L2", "L3", "L4", "L5")

DEFAULT_CONTEXT_BUDGET = 88_000
MIN_CONTEXT_BUDGET = 2_000
DEFAULT_SNAPSHOT_EVERY = 15
SNAPSHOT_EVERY_RANGE = (10, 20)

# Share of the total budget per level. L4 also receives what the others
# leave unused.
LEVEL_SHARES: Dict[str, float] = {
    "L0": 0.05,
    "L1": 0.10,
    "L2": 0.05,
    "L3": 0.10,
    "L4": 0.55,
    "L5": 0.15,
}

# Conservative estimate: about 3 characters per token overestimates prose
# and stays close for code and JSON, so the real request is never larger
# than the estimate suggests.
CHARS_PER_TOKEN = 3

MIN_OBSERVATION_TOKENS = 200
SNAPSHOT_GOAL_CHARS = 400
SNAPSHOT_ARGUMENT_CHARS = 80
SNAPSHOT_RESULT_CHARS = 120


TRUNCATION_MARKER = "\n[... {omitted} characters omitted by the Context Manager ...]\n"


def estimate_tokens(text: str) -> int:
    """
    Conservative token estimate of a string.
    """
    if not text:
        return 0

    return (len(text) + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN


def truncate_to_tokens(text: str, max_tokens: int) -> str:
    """
    Fit text into max_tokens, keeping its head and its tail.
    """
    text = str(text)

    if estimate_tokens(text) <= max_tokens:
        return text

    if max_tokens <= 0:
        return ""

    budget_chars = max_tokens * CHARS_PER_TOKEN
    marker_chars = len(TRUNCATION_MARKER) + 12
    keep = max(0, budget_chars - marker_chars)
    head = (keep * 7) // 10
    tail = keep - head
    omitted = len(text) - head - tail

    return (
        text[:head]
        + TRUNCATION_MARKER.format(omitted=omitted)
        + (text[len(text) - tail:] if tail else "")
    )


def fit_attachments(attachments: list[Attachment], max_tokens: int) -> list[Attachment]:
    allowance = max_tokens // max(1, len(attachments))
    return [
        {**file, "text": truncate_to_tokens(file["text"], max(1, allowance - 50))}
        if "text" in file else file
        for file in attachments
    ]


def recovery_evidence_block(recovery: RecoveryContext, max_tokens: int) -> dict[str, Any]:
    block = {"level": "L3", "title": "Evidence from the previous run", "content": "", "trusted": False}
    overhead = estimate_tokens(render_block(block))
    block["content"] = truncate_to_tokens(recovery["evidence"], max(0, max_tokens - overhead))
    return block


def _env_int(name: str, default: int) -> int:
    # Control Plane value first (F4), then the environment.
    try:
        return int(config_value(name) or default)
    except ValueError:
        return default


@dataclass(frozen=True)
class ContextBudget:
    """
    Token budget of one model request.
    """

    total: int = DEFAULT_CONTEXT_BUDGET
    snapshot_every: int = DEFAULT_SNAPSHOT_EVERY

    def __post_init__(self) -> None:
        if self.total < MIN_CONTEXT_BUDGET:
            raise ValueError(
                f"Context budget must be at least {MIN_CONTEXT_BUDGET} tokens."
            )

        if self.snapshot_every <= 0:
            raise ValueError("snapshot_every must be greater than zero.")

    @classmethod
    def from_env(cls) -> "ContextBudget":
        """
        AEHUB_CONTEXT_BUDGET (tokens), lowered to what the smallest model of
        the chains can read (ADR-087), and AEHUB_SNAPSHOT_EVERY (tool calls,
        clamped to the 10-20 range of the spec).
        """
        from app.llm_config.context_window import window_budget

        low, high = SNAPSHOT_EVERY_RANGE
        total = _env_int("AEHUB_CONTEXT_BUDGET", DEFAULT_CONTEXT_BUDGET)
        # Never more than the smallest model of the chains can read (ADR-087).
        fits = window_budget()
        if fits is not None:
            total = min(total, fits)

        return cls(
            total=max(MIN_CONTEXT_BUDGET, total),
            snapshot_every=min(
                high,
                max(low, _env_int("AEHUB_SNAPSHOT_EVERY", DEFAULT_SNAPSHOT_EVERY)),
            ),
        )

    def cap(self, level: str) -> int:
        return int(self.total * LEVEL_SHARES[level])

    def for_model(self, label: Any) -> "ContextBudget":
        """
        This budget, lowered to what a model chosen for the command can read
        (roadmap point 6): a conversation handed over to a model with a
        smaller window than the chains' fits it. Unchanged for no model or
        one that reads at least as much.
        """
        from app.llm_config.context_window import WINDOW_SHARE, context_window

        provider, separator, model = str(label or "").partition(":")
        if not separator or not model:
            return self
        fits = int(context_window(model, provider) * WINDOW_SHARE)
        if fits >= self.total:
            return self
        return ContextBudget(total=max(MIN_CONTEXT_BUDGET, fits), snapshot_every=self.snapshot_every)


@dataclass
class ContextReport:
    """
    How one model request was assembled.
    """

    budget: int
    tokens: Dict[str, int] = field(default_factory=lambda: {level: 0 for level in LEVELS})
    observations_total: int = 0
    observations_in_window: int = 0
    observations_compacted: int = 0
    recalled: int = 0
    preferences: int = 0

    @property
    def total_tokens(self) -> int:
        return sum(self.tokens.values())

    @property
    def snapshot(self) -> bool:
        return self.observations_compacted > 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "budget": self.budget,
            "tokens": dict(self.tokens),
            "total_tokens": self.total_tokens,
            "observations_total": self.observations_total,
            "observations_in_window": self.observations_in_window,
            "observations_compacted": self.observations_compacted,
            "snapshot": self.snapshot,
            "recalled": self.recalled,
            "preferences": self.preferences,
        }


# ==============================================================================
# RENDERING (shared with the model adapters)
# ==============================================================================


def _as_observation(observation: Any) -> Observation:
    if isinstance(observation, Observation):
        return observation

    return Observation(**observation)


def observation_tokens(observation: Observation) -> int:
    """
    Tokens of one observation as the adapters render it (function call plus
    its output, untrusted fence included).
    """
    items = observation_to_input(observation)

    return estimate_tokens(json.dumps(items, ensure_ascii=False, default=str))


def _short(value: Any, limit: int) -> str:
    text = " ".join(str(value).split())

    return text if len(text) <= limit else text[: limit - 1] + "…"


def build_state_snapshot(
    goal: str,
    compacted: Sequence[Tuple[int, Observation]],
    total_calls: int,
    feedback: Optional[str],
    max_tokens: int,
) -> str:
    """
    Deterministic State Snapshot of the compacted tool calls.

    Output of untrusted tools is never quoted here: the snapshot is trusted
    context, so external text must not be laundered into it.
    """
    completed: List[str] = []
    failed: List[str] = []

    for number, observation in compacted:
        arguments = _short(
            json.dumps(observation.arguments or {}, ensure_ascii=False, default=str),
            SNAPSHOT_ARGUMENT_CHARS,
        )
        name = observation.tool_name or "tool"
        content = str(observation.content)

        if observation.trusted:
            outcome = _short(content, SNAPSHOT_RESULT_CHARS)
        else:
            outcome = (
                f"(untrusted output, {len(content)} characters, withheld "
                "from the summary)"
            )

        line = f"- #{number} {name} {arguments} → {outcome}"

        if observation.succeeded:
            completed.append(line)
        else:
            failed.append(line)

    pending = []

    if feedback:
        pending.append(
            "- Address the checker feedback: "
            + _short(feedback, SNAPSHOT_RESULT_CHARS * 2)
        )

    if failed:
        pending.append("- Decide whether the failed calls above must be retried.")

    pending.append("- Continue toward the goal; the most recent tool results follow.")

    def render(
        completed_lines: List[str],
        completed_omitted: int,
        failed_lines: List[str],
        failed_omitted: int,
    ) -> str:
        lines = [
            (
                f"STATE SNAPSHOT: {len(compacted)} earlier tool calls summarized "
                f"({total_calls} so far in this attempt)."
            ),
            f"Goal: {_short(goal, SNAPSHOT_GOAL_CHARS)}",
            "Completed:",
        ]

        if completed_omitted:
            lines.append(f"- ({completed_omitted} earlier calls omitted)")

        lines.extend(completed_lines or ([] if completed_omitted else ["- (none)"]))

        if failed_lines or failed_omitted:
            lines.append("Failed:")

            if failed_omitted:
                lines.append(f"- ({failed_omitted} earlier failures omitted)")

            lines.extend(failed_lines)

        lines.append("Pending:")
        lines.extend(pending)

        return "\n".join(lines)

    # Keep the newest calls that fit, failures first: they are what the
    # model most needs to act on.
    remaining = max_tokens - estimate_tokens(
        render([], len(completed), [], len(failed))
    )
    kept: Dict[str, List[str]] = {"failed": [], "completed": []}

    for key, lines in (("failed", failed), ("completed", completed)):
        for line in reversed(lines):
            cost = estimate_tokens(line) + 1

            if cost > remaining:
                break

            kept[key].append(line)
            remaining -= cost

        kept[key].reverse()

    text = render(
        kept["completed"],
        len(completed) - len(kept["completed"]),
        kept["failed"],
        len(failed) - len(kept["failed"]),
    )

    return truncate_to_tokens(text, max_tokens)


def _pack_lines(
    items: Sequence[str],
    max_tokens: int,
    item_cap: int,
) -> Tuple[List[str], int]:
    """
    Take items in order while they fit; each one is truncated to item_cap.
    """
    packed: List[str] = []
    used = 0

    for item in items:
        line = "- " + truncate_to_tokens(item, item_cap)
        cost = estimate_tokens(line) + 1

        if used + cost > max_tokens:
            break

        packed.append(line)
        used += cost

    return packed, used


# ==============================================================================
# CONTEXT MANAGER
# ==============================================================================


class ContextManager:
    """
    Builds each model request from the durable worker context.
    """

    def __init__(self, budget: Optional[ContextBudget] = None) -> None:
        self.budget = budget or ContextBudget.from_env()

    def build(
        self,
        worker_context: Dict[str, Any],
        system_prompt: str = "",
    ) -> Tuple[Dict[str, Any], ContextReport]:
        """
        Return the model context (a shallow copy of worker_context with a
        bounded task, context blocks and the recent observation window) and
        a report of the tokens spent per level.
        """
        task = worker_context.get("task") or {}
        # A model chosen for the command reads its own window (point 6).
        budget = self.budget.for_model(task.get("model") if isinstance(task, dict) else None)
        report = ContextReport(budget=budget.total)
        model_context = dict(worker_context)

        # L0: fixed system contract and tool schemas. Never trimmed.
        report.tokens["L0"] = estimate_tokens(system_prompt) + estimate_tokens(
            json.dumps(worker_context.get("tools") or [], ensure_ascii=False, default=str)
        )

        # L1: goal and checker feedback.
        task = worker_context.get("task") or {}
        goal = str(task.get("description", task) if isinstance(task, dict) else task)
        l1_cap = budget.cap("L1")
        attachments = task.get("attachments") if isinstance(task, dict) else None
        attachment_tokens = 0
        if attachments:
            fitted = fit_attachments(attachments, l1_cap // 2)
            attachment_tokens = sum(estimate_tokens(file.get("text", "")) + 50 for file in fitted)
            l1_cap = max(l1_cap // 2, l1_cap - attachment_tokens)
            task = {**task, "attachments": fitted}
        bounded_goal = truncate_to_tokens(goal, (l1_cap * 2) // 3)
        feedback = worker_context.get("feedback")
        bounded_feedback = (
            truncate_to_tokens(str(feedback), l1_cap - estimate_tokens(bounded_goal))
            if feedback
            else feedback
        )

        if isinstance(task, dict):
            model_context["task"] = {**task, "description": bounded_goal}
        else:
            model_context["task"] = bounded_goal

        model_context["feedback"] = bounded_feedback
        report.tokens["L1"] = attachment_tokens + estimate_tokens(bounded_goal) + estimate_tokens(
            str(bounded_feedback or "")
        )

        blocks: List[Dict[str, Any]] = []
        recovery = task.get("recovery") if isinstance(task, dict) else None
        if recovery:
            blocks.append({
                "level": "L1", "title": "Recovery goal", "content": RECOVERY_INSTRUCTIONS[recovery["mode"]], "trusted": True,
            })

        # L1: the run's plan and the state of each step (N7). Written by the
        # model itself; after untrusted content it is untrusted too.
        plan = worker_context.get("plan") or {}
        if plan.get("steps"):

            block = {
                "level": "L1",
                "title": "Your plan for this task (go on from the first step not done)",
                "content": truncate_to_tokens(render_plan(plan), max(200, l1_cap // 2)),
                "trusted": not worker_context.get("untrusted_context"),
            }
            blocks.append(block)

        # L2: trusted preferences and rules.
        preferences = [
            str(item.get("content", ""))
            for item in worker_context.get("preferences") or []
            if item.get("trusted", False)
        ]

        if preferences:
            lines, _ = _pack_lines(
                preferences,
                budget.cap("L2") - 30,
                max(50, budget.cap("L2") // 4),
            )

            if lines:
                blocks.append(
                    {
                        "level": "L2",
                        "title": "User preferences and project rules",
                        "content": "\n".join(lines),
                        "trusted": True,
                    }
                )
                report.preferences = len(lines)

        # L5: recalled long-term memories, trusted and untrusted apart.
        recalled = worker_context.get("recalled") or []

        if recalled:
            l5_left = budget.cap("L5")
            item_cap = max(50, budget.cap("L5") // 3)

            for trusted, title in (
                (True, "Recalled memories (earlier sessions)"),
                (False, "Recalled memories from untrusted runs"),
            ):
                group = [
                    f"[{item.get('kind', 'memory')}] {item.get('content', '')}"
                    for item in recalled
                    if bool(item.get("trusted", False)) is trusted
                ]

                if not group or l5_left <= 80:
                    continue

                lines, _ = _pack_lines(group, l5_left - 80, item_cap)

                if not lines:
                    continue

                block = {
                    "level": "L5",
                    "title": title,
                    "content": "\n".join(lines),
                    "trusted": trusted,
                }
                blocks.append(block)
                l5_left -= estimate_tokens(render_block(block))
                report.recalled += len(lines)

        for block in blocks:
            report.tokens[str(block["level"])] += estimate_tokens(render_block(block))

        # L4: the window since the last snapshot boundary, newest first,
        # within what the other levels leave free.
        observations = [
            _as_observation(observation)
            for observation in worker_context.get("observations") or []
        ]
        numbered = list(enumerate(observations, start=1))
        # Compaction happens every snapshot_every calls; the call just made
        # always stays in the window.
        boundary = (
            (max(0, len(observations) - 1) // budget.snapshot_every)
            * budget.snapshot_every
        )
        window = numbered[boundary:]
        compacted = numbered[:boundary]

        l3_reserve = budget.cap("L3")
        l4_cap = budget.total - (
            report.tokens["L0"]
            + report.tokens["L1"]
            + report.tokens["L2"]
            + report.tokens["L5"]
            + l3_reserve
        )
        per_observation = max(MIN_OBSERVATION_TOKENS, budget.cap("L4") // 4)

        kept: List[Tuple[int, Observation]] = []
        used = 0

        for index in range(len(window) - 1, -1, -1):
            number, observation = window[index]
            # Without its noise first (ADR-087), then cut to its share.
            bounded = observation.model_copy(
                update={
                    "content": truncate_to_tokens(
                        compact_output(
                            str(observation.content),
                            per_observation * CHARS_PER_TOKEN,
                        ),
                        per_observation,
                    )
                }
            )
            cost = observation_tokens(bounded)

            # The newest result always reaches the model: it answers the
            # call the model just made.
            if kept and used + cost > l4_cap:
                compacted.extend(window[: index + 1])
                compacted.sort(key=lambda item: item[0])
                break

            kept.append((number, bounded))
            used += cost

        kept.reverse()
        model_context["observations"] = [observation for _, observation in kept]
        report.tokens["L4"] = used
        report.observations_total = len(observations)
        report.observations_in_window = len(kept)
        report.observations_compacted = len(compacted)

        # L3: backend run status and the working set that left the window.
        previous_run = worker_context.get("previous_run_summary")
        if previous_run:
            block = {
                "level": "L3",
                "title": "ÆHub run status from the backend",
                "content": previous_run,
                "trusted": True,
            }
            blocks.append(block)
            report.tokens["L3"] = estimate_tokens(render_block(block))

        if recovery:
            block = recovery_evidence_block(recovery, l3_reserve // 2 if compacted else l3_reserve)
            blocks.append(block)
            report.tokens["L3"] += estimate_tokens(render_block(block))

        if compacted:
            snapshot = build_state_snapshot(
                goal=goal,
                compacted=compacted,
                total_calls=len(observations),
                feedback=str(feedback) if feedback else None,
                max_tokens=l3_reserve - report.tokens["L3"] - 30,
            )
            block = {
                "level": "L3",
                "title": "Working set",
                "content": snapshot,
                "trusted": True,
            }
            blocks.append(block)
            report.tokens["L3"] += estimate_tokens(render_block(block))

        order = {"L1": 0, "L2": 1, "L5": 2, "L3": 3}
        model_context["context_blocks"] = sorted(
            blocks,
            key=lambda block: order[block["level"]],
        )

        return model_context, report

    def fit_trace(
        self,
        trace: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        Bound the tool trace handed to the Critic: newest results first,
        within the Recent level budget.
        """
        cap = self.budget.cap("L4")
        per_item = max(MIN_OBSERVATION_TOKENS, cap // 8)
        kept: List[Dict[str, Any]] = []
        used = 0

        for item in reversed(trace):
            content = truncate_to_tokens(str(item.get("content", "")), per_item)
            cost = estimate_tokens(content) + 10

            if kept and used + cost > cap:
                break

            kept.append({**item, "content": content})
            used += cost

        kept.reverse()
        omitted = len(trace) - len(kept)

        if omitted:
            kept.insert(
                0,
                {
                    "tool_call_id": "context-manager",
                    "content": f"{omitted} earlier tool results omitted.",
                },
            )

        return kept


__all__ = [
    "DEFAULT_CONTEXT_BUDGET",
    "LEVELS",
    "LEVEL_SHARES",
    "ContextBudget",
    "ContextManager",
    "ContextReport",
    "UNTRUSTED_MEMORY_NOTICE",
    "build_state_snapshot",
    "estimate_tokens",
    "observation_tokens",
    "render_block",
    "truncate_to_tokens",
]
