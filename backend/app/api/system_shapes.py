"""
@file backend/app/api/system_shapes.py
@description The bodies of the /api/system routes (Z3, ADR-050): the state
of the app, the database, the event bus and the memory, the command times
against their promises, the flight recorder search, the offline evals, the
access key rotation, the backend's recent warnings and the update check.
"""

from __future__ import annotations

from typing import Dict, List, Literal, Optional

from pydantic import Field

from app.api.run_shapes import TimelineEvent
from app.api.shapes import Shape


class AppStatus(Shape):
    # Set by the desktop shell when it starts the engine.
    version: Optional[str]
    desktop: bool
    python: str
    pid: int
    started_at: str
    uptime_seconds: float


class DatabaseStatus(Shape):
    ok: bool
    dialect: str
    latency_ms: Optional[float]
    # The Alembic revision of the database (D1); None before the first migration.
    revision: Optional[str]
    # The newest revision shipped with this code.
    head: str
    error: Optional[str]


class BusStatus(Shape):
    kind: Literal["memory", "redis"]
    ok: bool
    error: Optional[str]


class StartupParameter(Shape):
    name: str
    # Redacted: a password inside a URL never shows.
    value: Optional[str]
    source: Literal["environment", "default", "unset"]


class MemoryGroup(Shape):
    bytes: int
    processes: int


class MemoryGroups(Shape):
    backend: MemoryGroup
    postgres: MemoryGroup
    browser: MemoryGroup
    window: MemoryGroup
    other: MemoryGroup


class MachineMemory(Shape):
    total_bytes: int
    available_bytes: int


class LoadedModel(Shape):
    """A local model in memory: voice (F9) or the embedder (O1)."""

    kind: Literal["stt", "tts", "embedder"]
    config: List[str]
    idle_seconds: float


class ProcessMemory(Shape):
    groups: MemoryGroups
    total_bytes: int
    machine: MachineMemory
    voice: List[LoadedModel]


class AccessKeyStatus(Shape):
    can_rotate: bool


class SystemView(Shape):
    app: AppStatus
    database: DatabaseStatus
    event_bus: BusStatus
    startup: List[StartupParameter]
    memory: ProcessMemory
    access_key: AccessKeyStatus


class PhaseMedians(Shape):
    model: Optional[float]
    critic: Optional[float]
    tools: Optional[float]


class Promise(Shape):
    """How soon something shows and how long the whole command may take; None: it depends on the task."""

    visible: Optional[float]
    total: Optional[float]


class ClassTimings(Shape):
    count: int
    failed: int
    total_median: Optional[float]
    total_p95: Optional[float]
    visible_median: Optional[float]
    visible_p95: Optional[float]
    word_median: Optional[float]
    phases_median: PhaseMedians
    target: Promise
    # None before the first command of the class.
    within: Optional[bool]


class ClassesTimings(Shape):
    instant: ClassTimings
    simple: ClassTimings
    tools: ClassTimings
    agentic: ClassTimings


class VoiceTimings(Shape):
    """From the end of a spoken command to the first word read back (Z6, ADR-066)."""

    count: int
    median: Optional[float]
    p95: Optional[float]
    target: float
    # None before the first spoken command.
    within: Optional[bool]


class VoiceSample(Shape):
    seconds: float = Field(gt=0, le=600)


class VoiceKept(Shape):
    kept: bool


class TimingsView(Shape):
    classes: ClassesTimings
    commands: int
    kept: int
    voice: VoiceTimings


class UpdateCheck(Shape):
    current: Optional[str]
    latest: Optional[str]
    newer: Optional[bool]
    published_at: Optional[str]
    notes: Optional[str]
    error: Optional[str]


class RecorderResult(Shape):
    matched: int
    # Newest first.
    events: List[TimelineEvent]
    truncated: bool
    file_bytes: int


class EvalCase(Shape):
    id: str
    category: str
    passed: bool
    critical: bool
    status: str
    cost: float
    failures: List[str]


class EvalState(Shape):
    status: Literal["idle", "running", "passed", "failed", "error"]
    started_at: Optional[str]
    finished_at: Optional[str]
    started_by: Optional[str]
    gate: bool
    # A baseline is there to compare with.
    baseline: bool
    metrics: Dict[str, float]
    cases: List[EvalCase]
    problems: List[str]
    error: Optional[str]


class RotatedKey(Shape):
    """The new key, in this answer only."""

    key: str
    sessions_closed: int


class LogEntry(Shape):
    at: str
    level: Literal["warning", "error", "critical"]
    logger: str
    message: str


class Logs(Shape):
    logs: List[LogEntry]
