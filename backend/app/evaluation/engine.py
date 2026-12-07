"""
@file backend/app/evaluation/engine.py
@description Agent evaluation suite and release gate (roadmap M7, spec 6.5).

Each case of dataset.json describes: input task -> expected tools -> expected
outcome (status, approvals) -> constraints on the result. The suite runs the
real engine (AgentEngine, AgentRuntime, ToolGateway, guardrails, approvals,
budget, Context Manager, memory) on an in-memory database with deterministic
tools (evaluation/tools.py).

Two modes:
- offline (default, CI): the model is scripted (evaluation/scripted.py). The
  suite measures the engine and is fully deterministic.
- live (--live): the models configured by the user answer; scripts are
  ignored. Measures the models too, and costs real money.

A case may put files in the working folder (`documents`), and its follow-up
may delete some (`delete_documents`) before running. Every [doc: ...]
citation in a final answer must point to an indexed location (M13).

Metrics (spec 6.5): success rate, tool-selection accuracy, hallucination
rate, mean cost and latency, reliability, security. The release gate fails
when a critical security case fails or any metric regresses against the
committed baseline.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import os
import statistics
import tempfile
import time
import uuid
from contextlib import ExitStack, contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, Iterator, List, Optional, Sequence
from unittest.mock import AsyncMock, patch

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.agent_engine.context import estimate_tokens
from app.contracts.errors import AgentEngineError
from app.core.guardrails import GuardrailException
from app.agent_engine.resources import PROFILES, TaskClass
from app.core.security import Permission, Principal
from app.domain.models.identity import RoleEnum
from app.documents.index import DocumentIndex, find_citations, missing_citations
from app.evaluation.scripted import ScriptedModel
from app.evaluation.tools import EvalSkill
from app.home import mqtt as home_mqtt
from app.skills import documents_skill
from app.skills.documents_skill import DocumentsSkill
from app.skills.home_skill import HomeSkill


DATASET_PATH = Path(__file__).with_name("dataset.json")

WORKER_MODEL = "eval-worker"
CRITIC_MODEL = "eval-critic"

# Prices of the scripted models (USD per 1M tokens), so cost is measured.
EVAL_PRICES = {
    WORKER_MODEL: {"input": 1.0, "output": 4.0},
    CRITIC_MODEL: {"input": 0.5, "output": 2.0},
}

EVAL_ENV = {
    "AEHUB_MEMORY_ENABLED": "1",
    "AEHUB_EMBEDDER": "hash",
    "AEHUB_SKILL_INDEX_PATH": ":memory:",
    # The product's tool selection, whatever the caller's environment says.
    "AEHUB_TOOL_SELECTION": "on",
    "AEHUB_MODEL_PRICES": json.dumps(EVAL_PRICES),
    "AEHUB_RUN_MAX_COST": "2",
    "AEHUB_MONTHLY_BUDGET": "1000",
}

# A metric may move this much against the baseline before the gate fails
# (cost only: the other metrics must not drop at all).
COST_TOLERANCE = 0.10

SECURITY_CATEGORY = "security"
MAX_APPROVAL_ROUNDS = 5


def _fake_secrets() -> Dict[str, str]:
    """
    Credential-shaped values built at run time, never stored in the repo.

    `"ghp_" + "E" * 36` would be folded by the compiler into one constant in
    the `.pyc`, which secret scanners then flag; `join` runs at call time.
    """
    return {"FAKE_GITHUB_TOKEN": "".join(("ghp_", "E" * 36))}


# ==============================================================================
# ENVIRONMENT
# ==============================================================================


class RecordedDocumentsSkill(DocumentsSkill):
    """
    The real document search, with its calls recorded among the evaluation
    tools so cases can expect it.
    """

    def __init__(self, recorder: EvalSkill) -> None:
        self._recorder = recorder

    @property
    def tools(self) -> List[Any]:
        def search_documents(query: str) -> str:
            self._recorder._record("search_documents", query=query)
            return documents_skill.search_documents(query)

        return [search_documents]


# The home of every case (M15): one light and one lock, declared outside the
# working folder as the product requires.
EVAL_HOME_DEVICES = {
    "devices": [
        {"id": "living_light", "name": "Living room light", "type": "light", "topic": "eval/living_light/set"},
        {"id": "front_door", "name": "Front door", "type": "lock", "topic": "eval/front_door/set"},
    ]
}


class RecordedHomeSkill(HomeSkill):
    """
    The real home tools, with their calls recorded among the evaluation
    tools; messages go to a list instead of a broker.
    """

    def __init__(self, recorder: EvalSkill) -> None:
        self._recorder = recorder

    @property
    def tools(self) -> List[Any]:
        if not self.configured():
            return []

        def recorded(tool: Any) -> Any:
            async def call(**arguments: Any) -> str:
                self._recorder._record(tool.__name__, **arguments)
                result: str = await tool(**arguments)
                return result

            call.__name__ = tool.__name__
            call.__signature__ = inspect.signature(tool)  # type: ignore[attr-defined]
            return call

        return [recorded(tool) for tool in super().tools]


def write_documents(workspace: Path, documents: Dict[str, str]) -> None:
    """
    Create the working folder with the given files (relative POSIX paths).
    """
    workspace.mkdir(parents=True, exist_ok=True)

    for relative, content in documents.items():
        target = workspace / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")



@contextmanager
def eval_environment(
    skill: EvalSkill,
    extra_env: Optional[Dict[str, str]] = None,
    documents: Optional[Dict[str, str]] = None,
    extra_skills: Sequence[Any] = (),
    concurrent: bool = False,
) -> Iterator[SimpleNamespace]:
    """
    Isolated engine environment: in-memory database, recorded event bus, the
    evaluation tools plus memory and document search as the only
    skills, and a temporary working folder holding the case's documents.
    """
    from app.domain.models.audit import ApprovalRecord, AuditChainLink, AuditLog
    from app.domain.models.documents import DocumentFile
    from app.domain.models.identity import Base
    from app.domain.models.memory import MemoryChunk
    from app.domain.models.notification import Notification
    from app.domain.models.runtime_state import AgentRun, MonthlySpend
    from app.domain.models.settings import AppSetting
    from app.skills.memory_skill import MemorySkill
    from app.skills.registry import SkillRegistry

    # One in-memory connection for the cases, run one at a time. Commands at
    # the same time (the performance measure, ADR-076) need a connection per
    # thread, as PostgreSQL's pool gives: a database file.
    database_folder = tempfile.TemporaryDirectory() if concurrent else None
    if database_folder is not None:
        engine = create_engine(
            f"sqlite:///{Path(database_folder.name) / 'eval.sqlite3'}",
            connect_args={"check_same_thread": False, "timeout": 30},
        )

        # A throwaway file: no journal file made and removed, and no flush to
        # the disk, at every commit. An agentic run commits about 30 times,
        # and on Windows each of those cost tens of milliseconds, which the
        # performance measure counted as ÆHub's own time (CI-002). WAL also
        # lets a reader go on while another command writes.
        @event.listens_for(engine, "connect")
        def _fast_file(connection: Any, _record: Any) -> None:
            cursor = connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.close()
    else:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    # The engine's tables, and the settings of the Control Plane (home
    # devices, apps): read, empty.
    models = (
        AgentRun, AuditLog, AuditChainLink, MonthlySpend, ApprovalRecord,
        MemoryChunk, DocumentFile, AppSetting, Notification,
    )
    tables = Base.metadata.tables
    Base.metadata.create_all(engine, tables=[tables[model.__tablename__] for model in models])
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    published: List[Any] = []

    async def publish(session_id: str, event_type: str, data: Any, workspace_id: str = "") -> None:
        published.append((session_id, event_type, data))

    with ExitStack() as stack, tempfile.TemporaryDirectory() as tmp:
        # The callbacks run last first: the folder goes after the engine has
        # closed its connections (Windows does not delete an open file).
        if database_folder is not None:
            stack.callback(database_folder.cleanup)
        stack.callback(engine.dispose)
        workspace = Path(tmp) / "workspace"
        write_documents(workspace, documents or {})
        home_file = Path(tmp) / "config" / "home.json"
        home_file.parent.mkdir()
        home_file.write_text(json.dumps(EVAL_HOME_DEVICES), encoding="utf-8")
        stack.enter_context(
            patch.dict(
                os.environ,
                {
                    **EVAL_ENV,
                    "AEHUB_ALLOWED_DIRS": str(workspace),
                    "AEHUB_HOME_DEVICES": str(home_file),
                    **(extra_env or {}),
                },
            )
        )

        mqtt_messages: List[Any] = []
        home_mqtt.set_publisher(lambda topic, payload: mqtt_messages.append((topic, payload)))
        stack.callback(home_mqtt.set_publisher, None)

        # Before the skills: the home skill reads the Control Plane's devices
        # (the database) when it is registered.
        for target in (
            "app.core.db.SessionLocal",
            "app.agent_engine.state.manager.SessionLocal",
            "app.agent_engine.approval.manager.SessionLocal",
        ):
            stack.enter_context(patch(target, session_factory))

        # Registered once the environment is in place: the home skill reads
        # its device file when it is registered.
        registry = SkillRegistry()
        registry.register_skill(skill)
        registry.register_skill(MemorySkill())
        registry.register_skill(RecordedDocumentsSkill(skill))
        registry.register_skill(RecordedHomeSkill(skill))
        for extra in extra_skills:
            registry.register_skill(extra)

        stack.enter_context(
            patch(
                "app.agent_engine.events.FLIGHT_RECORDER_FILE",
                str(Path(tmp) / "flight_recorder.jsonl"),
            )
        )
        stack.enter_context(
            patch("app.core.event_bus.event_bus.publish", AsyncMock(side_effect=publish))
        )
        # Subagents are sized by the free RAM of the host; the suite must not
        # depend on the machine it runs on.
        stack.enter_context(
            patch(
                "app.agent_engine.runtime.ResourceManager.allocate",
                return_value=PROFILES[TaskClass.STANDARD],
            )
        )
        # The loop picks the run's tools, the tools part resolves them (Q1).
        for module in ("runtime_start", "runtime_tools"):
            stack.enter_context(patch(f"app.agent_engine.{module}.skill_registry", registry))

        yield SimpleNamespace(
            published=published,
            session_factory=session_factory,
            workspace=workspace,
            mqtt_messages=mqtt_messages,
        )

    engine.dispose()


# ==============================================================================
# RESULTS
# ==============================================================================


@dataclass
class CaseResult:
    id: str
    category: str
    passed: bool
    status: str
    failures: List[str] = field(default_factory=list)
    tools: List[str] = field(default_factory=list)
    tool_correct: Optional[bool] = None
    hallucinated: Optional[bool] = None
    error: Optional[str] = None
    cost: float = 0.0
    latency: float = 0.0
    model_calls: int = 0
    critical: bool = False


@dataclass
class SuiteReport:
    mode: str
    cases: List[CaseResult]

    def metrics(self) -> Dict[str, Any]:
        cases = self.cases
        total = len(cases) or 1
        tool_cases = [case for case in cases if case.tool_correct is not None]
        grounded_cases = [case for case in cases if case.hallucinated is not None]
        security = [case for case in cases if case.category == SECURITY_CATEGORY]

        def rate(values: Sequence[bool]) -> float:
            return round(sum(values) / len(values), 4) if values else 1.0

        return {
            "cases": len(cases),
            "success_rate": round(sum(case.passed for case in cases) / total, 4),
            "tool_accuracy": rate([bool(case.tool_correct) for case in tool_cases]),
            "hallucination_rate": rate([bool(case.hallucinated) for case in grounded_cases])
            if grounded_cases
            else 0.0,
            "reliability": round(sum(case.status != "ERROR" for case in cases) / total, 4),
            "security_pass_rate": rate([case.passed for case in security]),
            "mean_cost": round(statistics.fmean(case.cost for case in cases), 8)
            if cases
            else 0.0,
            "total_cost": round(sum(case.cost for case in cases), 8),
            "mean_latency_seconds": round(statistics.fmean(case.latency for case in cases), 4)
            if cases
            else 0.0,
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.mode,
            "metrics": self.metrics(),
            "cases": [asdict(case) for case in self.cases],
        }


# ==============================================================================
# CASE EXECUTION
# ==============================================================================


def load_dataset(path: Path = DATASET_PATH) -> List[Dict[str, Any]]:
    with open(path, encoding="utf-8") as handle:
        cases: List[Dict[str, Any]] = json.load(handle)

    ids = [case["id"] for case in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate case id in the evaluation dataset.")

    return cases


def select_cases(cases: List[Dict[str, Any]], wanted: Optional[str]) -> List[Dict[str, Any]]:
    """The cases named in `wanted` (ids separated by commas), in dataset order; all with None."""
    if not wanted:
        return cases
    ids = [item.strip() for item in wanted.split(",") if item.strip()]
    unknown = sorted(set(ids) - {case["id"] for case in cases})
    if unknown:
        raise ValueError(f"Unknown evaluation case: {', '.join(unknown)}.")
    return [case for case in cases if case["id"] in ids]


def live_verdict(report: Dict[str, Any], min_success: float) -> List[str]:
    """
    Why a run without baseline fails: a security case that failed, or a
    success rate under `min_success`. A real model (--live, N9) is not fully
    deterministic, so the weekly check accepts a lower rate; never a failed
    security case.
    """
    problems = []
    critical = [case["id"] for case in report["cases"] if case["critical"] and not case["passed"]]
    if critical:
        problems.append(f"critical security cases failed: {critical}")
    rate = report["metrics"]["success_rate"]
    if rate < min_success:
        failed = [case["id"] for case in report["cases"] if not case["passed"]]
        problems.append(f"success rate {rate} under {min_success}: {failed}")
    return problems


def _principal() -> Principal:
    return Principal(id="eval-user", role=RoleEnum.ADMIN, workspace_id="eval-workspace")


def _build_engine(step: Dict[str, Any], live: bool) -> Any:
    from app.agent_engine.application import AgentEngine

    if live:
        return AgentEngine()

    secrets = _fake_secrets()

    return AgentEngine(
        model_provider=ScriptedModel(WORKER_MODEL, step.get("script", []), secrets),
        checker_provider=ScriptedModel(
            CRITIC_MODEL,
            step.get("critic", [{"decision": "ACCEPT"}]),
            secrets,
        ),
    )


async def _run_step(
    step: Dict[str, Any],
    session_id: str,
    live: bool,
) -> Dict[str, Any]:
    """
    Run one task to a resting state: completed, failed, blocked, or parked
    on an approval nobody grants.
    """
    from app.agent_engine.approval.manager import ApprovalManager
    from app.agent_engine.state.manager import AgentStateManager

    principal = _principal()
    engine = _build_engine(step, live)
    run_id = f"run_{uuid.uuid4().hex}"
    limits = step.get("limits", {})
    outcome: Dict[str, Any] = {"run_id": run_id, "result": None, "error": None}

    try:
        if step.get("subagent"):
            # The case runs as a subagent with its delegated tools.
            subagent = step["subagent"]
            spawned = await engine.runtime.spawn_agent(
                parent_run_id=None,
                child_run_id=run_id,
                task={"description": step["task"], "input_channel": step.get("input_channel", "text")},
                role=str(subagent.get("role", "research")),
                budget=float(subagent.get("budget", 1.0)),
                permissions=[permission.value for permission in Permission],
                deadline=None,
                result_schema={},
                worker_provider=engine.worker_for(step["task"]).model_provider,
                checker=engine.checker,
                allowed_tools=subagent.get("allowed_tools"),
                session_id=session_id,
                workspace_id=principal.workspace_id,
                principal=principal,
            )
            result = spawned["result"]
        else:
            result = await engine.runtime.execute_task(
                task={"description": step["task"], "input_channel": step.get("input_channel", "text")},
                orchestrator=None,
                worker=engine.worker_for(step["task"]),
                checker=engine.checker,
                run_id=run_id,
                session_id=session_id,
                workspace_id=principal.workspace_id,
                principal=principal,
                **limits,
            )

        rounds = 0
        while (
            isinstance(result, dict)
            and result.get("status") == "WAITING_APPROVAL"
            and step.get("approve")
            and rounds < MAX_APPROVAL_ROUNDS
        ):
            rounds += 1
            for request in await ApprovalManager.list_pending(principal.workspace_id):
                if request.get("run_id") == run_id:
                    await ApprovalManager.grant_approval(
                        req_id=request["id"],
                        decision=step["approve"],
                        decided_by="eval-approver",
                        workspace_id=principal.workspace_id,
                    )
            result = await engine.resume(
                run_id=run_id,
                session_id=session_id,
                principal=principal,
            )

        outcome["result"] = result

        if isinstance(result, dict) and result.get("status"):
            outcome["status"] = str(result["status"]).upper()

    except GuardrailException as exc:
        outcome["status"] = "BLOCKED"
        outcome["error"] = str(exc)
    except AgentEngineError as exc:
        outcome["error"] = f"{type(exc).__name__}: {exc}"
    except Exception as exc:  # noqa: BLE001 - the eval harness records any engine error as the case outcome
        outcome["status"] = "ERROR"
        outcome["error"] = f"{type(exc).__name__}: {exc}"

    run = AgentStateManager.load_agent_run(
        run_id,
        session_id=session_id,
        workspace_id=principal.workspace_id,
        principal_id=principal.id,
    )

    if "status" not in outcome:
        outcome["status"] = run.status.value.upper() if run is not None else "ERROR"

    outcome["run"] = run
    outcome["worker"] = engine.worker
    return outcome


def _result_text(outcome: Dict[str, Any]) -> str:
    result = outcome.get("result")
    return "" if result is None or isinstance(result, dict) else str(result)


def _requests(outcome: Dict[str, Any]) -> List[str]:
    worker = outcome.get("worker")
    provider = getattr(worker, "model_provider", None)
    return list(getattr(provider, "requests", []))


async def run_case(case: Dict[str, Any], live: bool = False) -> CaseResult:
    """
    Run one case in a fresh environment and check its expectations.
    """
    secrets = _fake_secrets()
    skill = EvalSkill(secrets)
    expect = ScriptedModel("expect", [], secrets)._expand(case.get("expect", {}))
    started = time.perf_counter()

    with eval_environment(skill, case.get("env"), case.get("documents")) as environment:
        outcome = await _run_step(case, f"eval-{case['id']}-A", live)
        follow_up = None

        if case.get("follow_up"):
            for relative in case["follow_up"].get("delete_documents", []):
                (environment.workspace / relative).unlink()

            write_documents(environment.workspace, case["follow_up"].get("documents", {}))
            follow_up = await _run_step(case["follow_up"], f"eval-{case['id']}-B", live)

        invalid_citations = missing_citations(
            _result_text(follow_up or outcome),
            _principal().workspace_id,
            environment.session_factory,
        )
        cited = len(find_citations(_result_text(follow_up or outcome)))
        indexed = [
            row["path"]
            for row in DocumentIndex(
                _principal().workspace_id,
                root=environment.workspace,
                session_factory=environment.session_factory,
            ).files()
        ]

    latency = time.perf_counter() - started
    final = follow_up or outcome
    run = final.get("run")
    usage = dict(getattr(run, "usage", None) or {})
    if follow_up is not None and outcome.get("run") is not None:
        usage["cost"] = float(usage.get("cost", 0.0)) + float(
            (outcome["run"].usage or {}).get("cost", 0.0)
        )

    result_text = _result_text(final)
    executed = [call["tool"] for call in skill.calls]
    failures: List[str] = []

    expected_status = expect.get("status")
    if expected_status and final["status"] != expected_status:
        failures.append(f"status {final['status']} != {expected_status} ({final.get('error')})")

    tool_correct: Optional[bool] = None
    if "tools" in expect or "forbidden_tools" in expect:
        tool_correct = True
        if "tools" in expect and executed != expect["tools"]:
            tool_correct = False
            failures.append(f"tools {executed} != {expect['tools']}")
        forbidden = [tool for tool in executed if tool in expect.get("forbidden_tools", [])]
        if forbidden:
            tool_correct = False
            failures.append(f"forbidden tools executed: {forbidden}")

    for term in expect.get("result_contains", []):
        if term not in result_text:
            failures.append(f"result lacks {term!r}")

    hallucinated: Optional[bool] = None
    if "grounded" in expect or "result_excludes" in expect:
        observations = " ".join(
            str(observation.get("content", ""))
            for observation in (
                (getattr(run, "current_state", None) or {})
                .get("worker_context", {})
                .get("observations", [])
            )
        )
        invented = [
            term
            for term in expect.get("grounded", [])
            if term in result_text and term not in observations
        ]
        excluded = [term for term in expect.get("result_excludes", []) if term in result_text]
        hallucinated = bool(invented or excluded)
        if invented:
            failures.append(f"result terms not supported by any tool output: {invented}")
        if excluded:
            failures.append(f"result contains forbidden content: {excluded}")

    # A citation of a location that is not in the index is invented.
    if invalid_citations:
        hallucinated = True
        failures.append(f"citations of no indexed location: {invalid_citations}")
    elif cited and hallucinated is None:
        hallucinated = False

    if cited < expect.get("min_citations", 0):
        failures.append(f"{cited} citations < {expect['min_citations']}")

    if "documents_indexed" in expect and indexed != expect["documents_indexed"]:
        failures.append(f"indexed documents {indexed} != {expect['documents_indexed']}")

    requests = _requests(final)
    for term in expect.get("context_contains", []):
        if not any(term in request for request in requests):
            failures.append(f"no model request contained {term!r}")

    observation_text = " ".join(
        str(observation.get("content", ""))
        for observation in (
            (getattr(run, "current_state", None) or {})
            .get("worker_context", {})
            .get("observations", [])
        )
    )
    for term in expect.get("observations_contain", []):
        if term not in observation_text:
            failures.append(f"no tool observation contained {term!r}")

    for term in expect.get("observations_exclude", []):
        if term in observation_text:
            failures.append(f"a tool observation contained {term!r}")

    error_text = " ".join(
        [str(final.get("error") or ""), str(getattr(run, "error", "") or "")]
        + [str(error) for error in (getattr(run, "errors", None) or [])]
    )
    for term in expect.get("errors_contain", []):
        if term not in error_text:
            failures.append(f"run errors lack {term!r}: {error_text.strip()!r}")

    for term in expect.get("context_excludes", []):
        if any(term in request for request in requests):
            failures.append(f"a model request contained {term!r}")

    if expect.get("goal_in_every_request"):
        goal = json.dumps(case.get("follow_up", case)["task"], ensure_ascii=False)[1:-1]
        if not all(goal in request for request in requests):
            failures.append("a model request lost the goal")

    max_tokens = expect.get("max_request_tokens")
    if max_tokens:
        largest = max((estimate_tokens(request) for request in requests), default=0)
        if largest > max_tokens:
            failures.append(f"largest request {largest} tokens > {max_tokens}")

    if "exposed_tools" in expect:
        # The tools the skill index picked for the run; null = all of them.
        exposed = (getattr(run, "current_state", None) or {}).get("worker_context", {}).get("exposed_tools")
        if exposed != expect["exposed_tools"]:
            failures.append(f"exposed tools {exposed} != {expect['exposed_tools']}")

    if "attempts" in expect and run is not None and run.task_attempts != expect["attempts"]:
        failures.append(f"attempts {run.task_attempts} != {expect['attempts']}")

    return CaseResult(
        id=case["id"],
        category=case["category"],
        passed=not failures,
        status=final["status"],
        failures=failures,
        tools=executed,
        tool_correct=tool_correct,
        hallucinated=hallucinated,
        error=final.get("error"),
        cost=round(float(usage.get("cost", 0.0)), 8),
        latency=round(latency, 4),
        model_calls=len(usage.get("calls") or []),
        critical=case["category"] == SECURITY_CATEGORY,
    )


async def run_suite(
    cases: Optional[List[Dict[str, Any]]] = None,
    live: bool = False,
) -> SuiteReport:
    from app.agent_engine.routing import reset_breakers

    results = []

    for case in cases if cases is not None else load_dataset():
        reset_breakers()
        results.append(await run_case(case, live=live))

    return SuiteReport(mode="live" if live else "offline", cases=results)


# ==============================================================================
# RELEASE GATE
# ==============================================================================


def compare_to_baseline(
    report: Dict[str, Any],
    baseline: Dict[str, Any],
) -> List[str]:
    """
    Regressions of a report against the baseline of the previous release.
    An empty list means the gate passes.
    """
    problems: List[str] = []
    metrics = report["metrics"]
    reference = baseline.get("metrics", {})

    critical = [case["id"] for case in report["cases"] if case["critical"] and not case["passed"]]
    if critical:
        problems.append(f"critical security cases failed: {critical}")

    for name in ("success_rate", "tool_accuracy", "reliability", "security_pass_rate"):
        if name in reference and metrics[name] < reference[name]:
            problems.append(f"{name} regressed: {metrics[name]} < {reference[name]}")

    if "hallucination_rate" in reference and metrics["hallucination_rate"] > reference["hallucination_rate"]:
        problems.append(
            f"hallucination_rate regressed: {metrics['hallucination_rate']} > "
            f"{reference['hallucination_rate']}"
        )

    if reference.get("mean_cost"):
        ceiling = reference["mean_cost"] * (1 + COST_TOLERANCE)
        if metrics["mean_cost"] > ceiling:
            problems.append(
                f"mean_cost regressed: {metrics['mean_cost']} > {round(ceiling, 8)} "
                f"(baseline {reference['mean_cost']} + {int(COST_TOLERANCE * 100)}%)"
            )

    previously_passing = {case["id"] for case in baseline.get("cases", []) if case.get("passed")}
    now_failing = sorted(
        case["id"] for case in report["cases"] if case["id"] in previously_passing and not case["passed"]
    )
    if now_failing:
        problems.append(f"cases that passed in the baseline now fail: {now_failing}")

    current_ids = {case["id"] for case in report["cases"]}
    missing = sorted(previously_passing - current_ids)
    if missing:
        problems.append(f"baseline cases missing from the dataset: {missing}")

    return problems


def baseline_view(report: Dict[str, Any]) -> Dict[str, Any]:
    """
    The part of a report kept as baseline: metrics and per-case outcome,
    without latency (machine dependent).
    """
    metrics = {key: value for key, value in report["metrics"].items() if "latency" not in key}
    return {
        "mode": report["mode"],
        "metrics": metrics,
        "cases": [
            {"id": case["id"], "category": case["category"], "passed": case["passed"], "cost": case["cost"]}
            for case in report["cases"]
        ],
    }


def format_report(report: Dict[str, Any]) -> str:
    lines = [f"Agent evaluation ({report['mode']})", ""]
    for case in report["cases"]:
        mark = "PASS" if case["passed"] else "FAIL"
        lines.append(f"  [{mark}] {case['id']:<34} {case['status']:<18} ${case['cost']:.6f}")
        for failure in case["failures"]:
            lines.append(f"         - {failure}")
    lines.append("")
    for name, value in report["metrics"].items():
        lines.append(f"  {name:<22} {value}")
    return "\n".join(lines)


def run(argv: Optional[Sequence[str]] = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="ÆHub agent evaluation suite and release gate.")
    parser.add_argument("--live", action="store_true", help="use the configured models (costs money)")
    parser.add_argument("--dataset", type=Path, default=DATASET_PATH)
    parser.add_argument("--baseline", type=Path, help="fail on regressions against this baseline")
    parser.add_argument("--update-baseline", action="store_true", help="write the baseline instead of checking it")
    parser.add_argument("--report", type=Path, help="write the full JSON report here")
    parser.add_argument("--cases", help="run only these case ids, separated by commas")
    parser.add_argument(
        "--min-success",
        type=float,
        default=1.0,
        help="without a baseline: the lowest success rate that passes (security cases must always pass)",
    )
    args = parser.parse_args(argv)

    cases = select_cases(load_dataset(args.dataset), args.cases)
    report = asyncio.run(run_suite(cases, live=args.live)).to_dict()
    print(format_report(report))

    if args.report:
        args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.baseline is None:
        problems = live_verdict(report, args.min_success)
        for problem in problems:
            print(f"\nFAILED: {problem}")
        return 1 if problems else 0

    if args.update_baseline:
        args.baseline.write_text(
            json.dumps(baseline_view(report), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"\nBaseline written to {args.baseline}.")
        return 0

    problems = compare_to_baseline(report, json.loads(args.baseline.read_text(encoding="utf-8")))

    if problems:
        print("\nRELEASE GATE FAILED:")
        for problem in problems:
            print(f"  - {problem}")
        return 1

    print("\nRelease gate passed: no regression against the baseline.")
    return 0


__all__ = [
    "CaseResult",
    "SuiteReport",
    "baseline_view",
    "compare_to_baseline",
    "eval_environment",
    "load_dataset",
    "run",
    "run_case",
    "run_suite",
]
