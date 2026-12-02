"""
@file backend/app/agent_engine/timings.py
@description How long each command takes, phase by phase (Z1, ADR-048).

The orchestrator opens a CommandTiming for every command of the Nucleo
(`timing_command`). The places every command passes through add to it:
- the model adapter: the time of each model request ("model", or "critic"
  inside `timing_phase("critic")`);
- the Tool Gateway: the time each tool runs ("tools");
- the run events and the draft: the first thing the user can see, and the
  first word of the answer.

The class of a command comes from what it did:
- "instant": an instant command (ADR-035), with no model;
- "simple": the model answered with no tool;
- "tools": the model used a tool (other than the plan's);
- "agentic": the model wrote a plan of steps (ADR-047).

When it arrives, before any model call, a command gets a guess (Z1-B):
"simple" or "long", from the role the triage picks by its text. The Nucleo
shows it with the median time of the past commands with the same guess.

The voice (Z6, ADR-066): the Nucleo measures, for a command said aloud,
the time from the end of the sentence to the first word read back, and
sends it here (`record_voice`). The promise: within VOICE_TARGET seconds
with a cloud model.

Each class has a promise (TARGETS): how soon something shows, and how long
the whole command may take. The last finished commands are kept in memory
for the SISTEMA page and the estimate the Nucleo shows (Z1-B), and go to
Prometheus as histograms.
"""

from __future__ import annotations

import statistics
import threading
import time
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Deque, Dict, Iterator, List, Optional

from prometheus_client import Histogram

CLASSES = ("instant", "simple", "tools", "agentic")

# What each class promises, in seconds (a proposal of Roadmap 3, Z1):
# "visible": something shows (a word of the answer, a tool in use, the plan);
# "total": the whole command, None when it depends on the task.
TARGETS: Dict[str, Dict[str, Optional[float]]] = {
    "instant": {"visible": 0.3, "total": 0.3},
    "simple": {"visible": 1.5, "total": 5.0},
    "tools": {"visible": 2.0, "total": None},
    "agentic": {"visible": 5.0, "total": None},
}

# From the end of the spoken sentence to the first word read back (Z6).
VOICE_TARGET = 2.0

# The events that show the user something is happening.
VISIBLE_EVENTS = frozenset(
    {
        "tool.proposed",
        "tool.approval_required",
        "approval.requested",
        "plan.updated",
        "subagent.spawned",
    }
)
PLAN_TOOLS = frozenset({"plan_steps", "plan_step"})

# How many finished commands are kept for the medians.
RECENT = 500

_BUCKETS = (0.1, 0.3, 0.5, 1.0, 1.5, 2.0, 3.0, 5.0, 10.0, 20.0, 30.0, 60.0, 120.0, 300.0, 900.0)

COMMAND_SECONDS = Histogram(
    "aehub_command_seconds", "How long a command of the Nucleo took.", ["request_class"], buckets=_BUCKETS
)
FIRST_VISIBLE_SECONDS = Histogram(
    "aehub_command_first_visible_seconds",
    "How long until a command showed something.",
    ["request_class"],
    buckets=_BUCKETS,
)
VOICE_SECONDS = Histogram(
    "aehub_voice_first_word_seconds",
    "From the end of a spoken command to the first word read back.",
    buckets=_BUCKETS,
)
PHASE_SECONDS = Histogram(
    "aehub_command_phase_seconds", "Time of a command in each phase.", ["phase"], buckets=_BUCKETS
)


@dataclass
class CommandTiming:
    """The clock of one command."""

    started: float = field(default_factory=time.monotonic)
    # The class guessed when the command arrived (Z1-B); "" when none.
    guess: str = ""
    request_class: str = "simple"
    phases: Dict[str, float] = field(default_factory=lambda: {"model": 0.0, "critic": 0.0, "tools": 0.0})
    first_visible: Optional[float] = None
    first_word: Optional[float] = None
    # Kept out of the medians: a decided approval resumes someone else's work.
    counted: bool = True
    finished: bool = False
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def _since(self) -> float:
        return time.monotonic() - self.started

    def visible(self) -> None:
        if self.first_visible is None:
            self.first_visible = self._since()

    def word(self) -> None:
        if self.first_word is None:
            self.first_word = self._since()
        self.visible()

    def event(self, event_type: str, tool: Optional[str] = None) -> None:
        if event_type in VISIBLE_EVENTS:
            self.visible()
        if event_type == "plan.updated":
            self.request_class = "agentic"
        elif event_type == "tool.proposed" and tool not in PLAN_TOOLS and self.request_class == "simple":
            self.request_class = "tools"

    def add(self, phase: str, seconds: float) -> None:
        with self._lock:
            self.phases[phase] = self.phases.get(phase, 0.0) + max(seconds, 0.0)

    def finish(self, outcome: str) -> Optional[Dict[str, Any]]:
        """The command ended: keep it and send it to Prometheus once. None when not counted."""
        with self._lock:
            if self.finished:
                return None
            self.finished = True
        total = self._since()
        if self.first_visible is None and outcome == "ok":
            # The answer itself is the first thing shown.
            self.first_visible = total
        if not self.counted:
            return None
        record = {
            "at": datetime.now(timezone.utc).isoformat(),
            "request_class": self.request_class,
            "guess": self.guess,
            "outcome": outcome,
            "total": round(total, 3),
            "first_visible": None if self.first_visible is None else round(self.first_visible, 3),
            "first_word": None if self.first_word is None else round(self.first_word, 3),
            "phases": {name: round(value, 3) for name, value in self.phases.items()},
        }
        _remember(record)
        if outcome == "ok":
            COMMAND_SECONDS.labels(self.request_class).observe(total)
            if self.first_visible is not None:
                FIRST_VISIBLE_SECONDS.labels(self.request_class).observe(self.first_visible)
            for name, value in self.phases.items():
                if value:
                    PHASE_SECONDS.labels(name).observe(value)
        return record


_current: ContextVar[Optional[CommandTiming]] = ContextVar("aehub_command_timing", default=None)
_phase: ContextVar[str] = ContextVar("aehub_timing_phase", default="model")

_recent: Deque[Dict[str, Any]] = deque(maxlen=RECENT)
_recent_lock = threading.Lock()
_voice: Deque[float] = deque(maxlen=RECENT)


def record_voice(seconds: float) -> None:
    """One spoken command: from the end of the sentence to the first word read back."""
    with _recent_lock:
        _voice.append(round(seconds, 3))
    VOICE_SECONDS.observe(seconds)


def voice_stats() -> Dict[str, Any]:
    with _recent_lock:
        values = list(_voice)
    p95 = _percentile(values, 0.95)
    return {
        "count": len(values),
        "median": _median(values),
        "p95": p95,
        "target": VOICE_TARGET,
        "within": None if not values else p95 is not None and p95 <= VOICE_TARGET,
    }


def _remember(record: Dict[str, Any]) -> None:
    with _recent_lock:
        _recent.append(record)


def recent() -> List[Dict[str, Any]]:
    with _recent_lock:
        return list(_recent)


def reset() -> None:
    """Forget the finished commands (tests)."""
    with _recent_lock:
        _recent.clear()
        _voice.clear()


def current_timing() -> Optional[CommandTiming]:
    return _current.get()


@contextmanager
def timing_command(guess: str = "") -> Iterator[CommandTiming]:
    """Open the clock of a command; tasks started inside keep it."""
    timing = CommandTiming(guess=guess)
    token = _current.set(timing)
    try:
        yield timing
    finally:
        _current.reset(token)


@contextmanager
def timing_phase(name: str) -> Iterator[None]:
    """Model requests inside count toward `name` (the Critic's)."""
    token = _phase.set(name)
    try:
        yield
    finally:
        _phase.reset(token)


def model_time(seconds: float) -> None:
    timing = _current.get()
    if timing is not None:
        timing.add(_phase.get(), seconds)


def tool_time(seconds: float) -> None:
    timing = _current.get()
    if timing is not None:
        timing.add("tools", seconds)


def note_event(event_type: str, tool: Optional[str] = None) -> None:
    timing = _current.get()
    if timing is not None:
        timing.event(event_type, tool)


def note_word() -> None:
    timing = _current.get()
    if timing is not None:
        timing.word()


def _percentile(values: List[float], share: float) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(share * (len(ordered) - 1))))
    return round(ordered[index], 3)


def _median(values: List[float]) -> Optional[float]:
    return round(statistics.median(values), 3) if values else None


def stats() -> Dict[str, Any]:
    """Medians and 95th percentiles of the finished commands, by class, against the promises."""
    records = recent()
    classes: Dict[str, Any] = {}
    for name in CLASSES:
        done = [record for record in records if record["request_class"] == name and record["outcome"] == "ok"]
        totals = [record["total"] for record in done]
        visible = [record["first_visible"] for record in done if record["first_visible"] is not None]
        words = [record["first_word"] for record in done if record["first_word"] is not None]
        target = TARGETS[name]
        visible_p95 = _percentile(visible, 0.95)
        total_p95 = _percentile(totals, 0.95)
        within = None
        if done:
            within = (target["visible"] is None or (visible_p95 is not None and visible_p95 <= target["visible"])) and (
                target["total"] is None or (total_p95 is not None and total_p95 <= target["total"])
            )
        classes[name] = {
            "count": len(done),
            "failed": sum(1 for record in records if record["request_class"] == name and record["outcome"] != "ok"),
            "total_median": _median(totals),
            "total_p95": total_p95,
            "visible_median": _median(visible),
            "visible_p95": visible_p95,
            "word_median": _median(words),
            "phases_median": {
                phase: _median([record["phases"].get(phase, 0.0) for record in done])
                for phase in ("model", "critic", "tools")
            },
            "target": dict(target),
            "within": within,
        }
    return {"classes": classes, "commands": len(records), "kept": RECENT, "voice": voice_stats()}


# What a command looks like when it arrives, before any model call (Z1-B):
# "simple" for the roles of short requests, "long" for the others.
GUESSES = ("simple", "long")


def command_guess(task: str, role: Optional[str] = None) -> str:
    """The guess from the role the triage picks by the text alone (no model call)."""
    from app.agent_engine.routing import triage_role
    from app.agent_engine.runtime import SIMPLE_ROLES

    try:
        picked = triage_role(task, role).value
    except ValueError:
        return "long"
    return "simple" if picked in SIMPLE_ROLES else "long"


def estimate(guess: str) -> Optional[float]:
    """The median time of the finished commands that arrived with the same guess; None without any."""
    totals = [record["total"] for record in recent() if record["guess"] == guess and record["outcome"] == "ok"]
    return _median(totals)


__all__ = [
    "CLASSES",
    "CommandTiming",
    "GUESSES",
    "command_guess",
    "TARGETS",
    "current_timing",
    "estimate",
    "model_time",
    "note_event",
    "note_word",
    "recent",
    "reset",
    "stats",
    "timing_command",
    "timing_phase",
    "tool_time",
]
