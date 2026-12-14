"""
@file backend/app/agent_engine/runtime_start.py
@description The start of a run: the checks of its arguments, its first state, the
restart of a persisted run (`_resume_run`) and the context of a retry (ADR-081).
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, Dict, Optional, Tuple

from app.agent_engine.app_access import scope_app_tools, wants_run_status
from app.agent_engine.delegation_request import asks_for_subagents, with_delegation
from app.agent_engine.events import EventDispatcher
from app.agent_engine.runtime_limits import (
    _ACTIVE_SEGMENTS,
    _LIVE_USAGE,
    _usd,  # noqa: F401 - re-exported, imported from here before Q1
    live_active_seconds,  # noqa: F401 - re-exported, imported from here before Q1
    live_usage,  # noqa: F401 - re-exported (api/runs.py)
)
from app.agent_engine.runtime_loop import _Ended, _RunLoop
from app.agent_engine.state.manager import AgentStateManager
from app.agent_engine.state.recent import previous_run_summary
from app.agent_engine.tool_selection import select_tools
from app.contracts.errors import MaxTurnsReachedError
from app.contracts.models import (
    AgentRun,
    AgentRunStatus,
    Observation,
)
from app.core.clock import utc_now
from app.core.guardrails import InputGuardrail
from app.core.security import (
    Principal,
    SubagentCapabilitySet,
)
from app.skills.registry import skill_registry

logger = logging.getLogger(__name__)

from app.agent_engine.runtime_host import RuntimeHost  # noqa: E402 - mixin split: the mixins compose after this module's setup


def _record_recovery(
    run_id: str, source_run_id: str, mode: str, session_id: str, principal: Principal,
) -> None:
    from app.core.db import SessionLocal
    from app.runtime.audit_chain import append_audit_record

    with SessionLocal() as db:
        append_audit_record(
            db, run_id=run_id, session_id=session_id, principal_id=principal.id, workspace_id=principal.workspace_id,
            tool_name=f"run.{mode}", risk="low", decision="ALLOW", success=True,
            execution_result=json.dumps({"source_run_id": source_run_id, "mode": mode}),
        )


class StartMixin(RuntimeHost):
    """The start of a run: the checks of its arguments, its first state and the"""

    @staticmethod
    def _check_execution_arguments(
        principal: Optional[Principal],
        session_id: str,
        workspace_id: str,
        max_attempts: int,
        max_turns: int,
        max_tool_calls: int,
        max_total_tool_calls: int,
    ) -> Principal:
        """
        The authenticated Principal of the run. Refuse a run without one of
        the execution workspace, without a session, or with a limit below one.
        """
        if principal is None:
            raise PermissionError(
                "Authenticated Principal is required for agent execution."
            )

        if not isinstance(principal, Principal):
            raise PermissionError(
                "Execution Principal is invalid."
            )

        if not principal.id:
            raise PermissionError(
                "Execution Principal is missing an identity."
            )

        if not session_id:
            raise ValueError(
                "session_id is required."
            )

        if not workspace_id:
            raise ValueError(
                "workspace_id is required."
            )

        if principal.workspace_id != workspace_id:
            raise PermissionError(
                "Principal workspace does not match execution workspace."
            )

        if max_attempts <= 0:
            raise ValueError(
                "max_attempts must be greater than zero."
            )

        if max_turns <= 0:
            raise ValueError(
                "max_turns must be greater than zero."
            )

        if max_tool_calls <= 0:
            raise ValueError(
                "max_tool_calls must be greater than zero."
            )

        if max_total_tool_calls <= 0:
            raise ValueError(
                "max_total_tool_calls must be greater than zero."
            )

        return principal

    async def _start_run(
        self,
        task: Dict[str, Any],
        run_id: str,
        parent_run_id: Optional[str],
        session_id: str,
        workspace_id: str,
        principal: Principal,
        capabilities: Optional[SubagentCapabilitySet],
        max_cost: Optional[float],
        inherit_untrusted: bool,
        max_attempts: int,
    ) -> Tuple[AgentRun, Dict[str, Any], Dict[str, Any], int, int, Optional[str]]:
        """
        A new run: the task through the input guardrail, preferences and
        memories recalled, the tools picked from the task, the run saved and
        announced. Returns the loop's starting state.
        """

        start_time = utc_now()
        current_attempt = 1
        turn = 0

        validated_description = InputGuardrail.validate(
            str(
                task.get(
                    "description",
                    task,
                )
            )
        )

        task = {
            **task,
            "description": validated_description,
        }

        preferences, recalled = await self._recall(
            workspace_id=workspace_id,
            principal_id=principal.id,
            query=validated_description,
            session_id=session_id,
        )

        worker_context: Dict[str, Any] = {
            "run_id": run_id,
            "session_id": session_id,
            "workspace_id": workspace_id,
            "principal_id": principal.id,
            "principal_role": principal.role.value,
            "task": task,
            "feedback": None,
            "observations": [],
            "resuming": False,
            "preferences": preferences,
            "recalled": recalled,
            "subagent_capabilities": (
                capabilities.model_dump()
                if capabilities is not None
                else None
            ),
            "max_cost": max_cost,
            # A subagent starts tainted when its parent has read
            # untrusted content, and so does a run that recalls an
            # untrusted memory: an injection read in an earlier session
            # (a web page, a document) is back in the prompt.
            "untrusted_context": bool(inherit_untrusted or task.get("attachments") or task.get("recovery"))
            or any(not item.get("trusted", False) for item in recalled),
            # The tools this run may see and call, picked from the
            # user's task alone (never from content read later); None
            # means all of them (M15, ADR-021).
            "exposed_tools": scope_app_tools(
                validated_description,
                select_tools(skill_registry, validated_description),
                skill_registry.get_registered_tool_names(),
                subagent=parent_run_id is not None or capabilities is not None,
                file_writes=skill_registry.get_skill("files") is not None,
            ),
        }
        # Asked for subagents in the owner's own words: the run may delegate
        # whatever the index picked, and must say so if it does not.
        requested = parent_run_id is None and capabilities is None and asks_for_subagents(validated_description)
        worker_context["subagents_requested"] = requested
        worker_context["exposed_tools"] = with_delegation(
            worker_context["exposed_tools"], skill_registry.get_registered_tool_names(), requested=requested,
        )
        recovery_mode = (task.get("recovery") or {}).get("mode")
        if recovery_mode == "analyze":
            worker_context["exposed_tools"] = []
        if not recovery_mode and parent_run_id is None and capabilities is None and (
            task.get("retry_of") or wants_run_status(validated_description)
        ):
            if summary := previous_run_summary(principal.id, workspace_id):
                worker_context["previous_run_summary"] = summary

        last_feedback: Optional[str] = None

        agent_run = AgentRun(
            run_id=run_id,
            # The run tree (F8): a subagent keeps its parent.
            parent_run_id=parent_run_id,
            session_id=session_id,
            workspace_id=workspace_id,
            principal_id=principal.id,
            role=principal.role.value,
            status=AgentRunStatus.RUNNING,
            task_attempts=current_attempt,
            current_state={
                "turn": turn,
                "worker_context": worker_context,
                "last_feedback": last_feedback,
            },
            created_at=start_time,
        )

        if recovery_mode in {"retry", "analyze", "repair"} and (source_run_id := task.get("retry_of")):
            await asyncio.to_thread(_record_recovery, run_id, source_run_id, recovery_mode, session_id, principal)

        AgentStateManager.save_agent_run(
            agent_run
        )

        EventDispatcher().dispatch(
            "run.started",
            run_id=run_id,
            parent_run_id=parent_run_id,
            session_id=session_id,
            workspace_id=workspace_id,
            # Only a role chosen for the command (F8); triage is not shown.
            role=task.get("role"),
            details={"max_attempts": max_attempts},
        )
        if recovery_mode in {"retry", "analyze", "repair"} and (source_run_id := task.get("retry_of")):
            EventDispatcher().dispatch(
                "run.recovery_requested", run_id=run_id, session_id=session_id, workspace_id=workspace_id,
                details={"mode": recovery_mode, "source_run_id": source_run_id},
            )

        _ACTIVE_SEGMENTS[run_id] = (0.0, time.monotonic())
        _LIVE_USAGE[run_id] = agent_run.usage

        return (
            agent_run,
            task,
            worker_context,
            current_attempt,
            turn,
            last_feedback,
        )

    # ==========================================================================
    # RESUMING A PERSISTED RUN
    # ==========================================================================

    async def _resume_run(
        self,
        loop: _RunLoop,
        *,
        principal: Principal,
        run_id: str,
        session_id: str,
        workspace_id: str,
    ) -> Optional[_Ended]:
        """
        An existing run: the persisted identity checked against the caller, the
        loop state restored, a terminal run refused, and a run waiting on an
        approval resumed with the decided call.
        Returns _Ended when the run ends here.
        """
        if loop.agent_run.session_id != session_id:
            raise PermissionError(
                "Persisted run session does not match the authenticated session."
            )

        if loop.agent_run.workspace_id != workspace_id:
            raise PermissionError(
                "Persisted run workspace does not match the execution workspace."
            )

        if loop.agent_run.principal_id != principal.id:
            raise PermissionError(
                "Persisted run principal does not match the authenticated Principal."
            )

        loop.current_attempt = max(
            1,
            loop.agent_run.task_attempts,
        )

        current_state = loop.agent_run.current_state or {}

        loop.turn = int(
            current_state.get(
                "turn",
                0,
            )
        )

        loop.worker_context = current_state.get(
            "worker_context"
        ) or {
            "run_id": run_id,
            "session_id": session_id,
            "workspace_id": workspace_id,
            "principal_id": principal.id,
            "principal_role": principal.role.value,
            "task": loop.task,
            "feedback": None,
            "observations": [],
            "resuming": True,
        }

        loop.worker_context["observations"] = [
            observation
            if isinstance(observation, Observation)
            else Observation(**observation)
            for observation in loop.worker_context.get(
                "observations",
                [],
            )
        ]

        loop.worker_context["run_id"] = run_id
        loop.worker_context["session_id"] = session_id
        loop.worker_context["workspace_id"] = workspace_id
        loop.worker_context["principal_id"] = principal.id
        loop.worker_context["principal_role"] = principal.role.value

        loop.last_feedback = current_state.get(
            "last_feedback"
        )

        if loop.agent_run.status == AgentRunStatus.COMPLETED:
            return _Ended(loop.agent_run.result)

        if loop.agent_run.status in {
            AgentRunStatus.FAILED,
            AgentRunStatus.CANCELLED,
            AgentRunStatus.EXPIRED,
        }:
            raise MaxTurnsReachedError(
                f"Task {run_id} cannot resume from terminal state "
                f"{loop.agent_run.status.value}."
            )

        # The persisted task is authoritative on resume: callers that
        # resume after an approval do not resend the original task.
        loop.task = loop.worker_context.get("task") or loop.task
        loop.worker_context["exposed_tools"] = with_delegation(
            scope_app_tools(
                str(loop.task.get("description", "")),
                loop.worker_context.get("exposed_tools"),
                skill_registry.get_registered_tool_names(),
                subagent=loop.agent_run.parent_run_id is not None or bool(loop.worker_context.get("subagent_capabilities")),
                file_writes=skill_registry.get_skill("files") is not None,
            ),
            skill_registry.get_registered_tool_names(),
            requested=bool(loop.worker_context.get("subagents_requested")),
        )
        if (loop.task.get("recovery") or {}).get("mode") == "analyze":
            loop.worker_context["exposed_tools"] = []

        _ACTIVE_SEGMENTS[run_id] = (
            float(loop.agent_run.usage.get("active_seconds", 0.0)),
            time.monotonic(),
        )
        _LIVE_USAGE[run_id] = loop.agent_run.usage

        if loop.agent_run.status == AgentRunStatus.WAITING_APPROVAL:
            outcome = await self._resume_pending_tool_call(
                agent_run=loop.agent_run,
                worker_context=loop.worker_context,
                principal=principal,
                session_id=session_id,
                workspace_id=workspace_id,
                run_id=run_id,
                current_attempt=loop.current_attempt,
                turn=loop.turn,
                last_feedback=loop.last_feedback,
            )

            if outcome is not None:
                return _Ended(outcome)

        return None

    # ==========================================================================
    # RETRY AFTER THE CRITIC
    # ==========================================================================

    @staticmethod
    def _retry_context(
        worker_context: Dict[str, Any],
        task: Dict[str, Any],
        last_feedback: Optional[str],
        principal: Principal,
        session_id: str,
        workspace_id: str,
        run_id: str,
    ) -> Dict[str, Any]:
        """
        The worker context of the next attempt after a Critic rejection:
        the Critic's feedback, earlier tool evidence and the run's retained
        preferences, memories, limits, taint and exposed tools.
        """
        return {
            "run_id": run_id,
            "session_id": session_id,
            "workspace_id": workspace_id,
            "principal_id": principal.id,
            "principal_role": principal.role.value,
            "task": task,
            "feedback": last_feedback,
            "observations": worker_context.get("observations") or [],
            "tools_used": worker_context.get("tools_used") or [],
            "resuming": False,
            "preferences": worker_context.get("preferences") or [],
            "recalled": worker_context.get("recalled") or [],
            "previous_run_summary": worker_context.get("previous_run_summary"),
            "subagent_capabilities": worker_context.get(
                "subagent_capabilities"
            ),
            "max_cost": worker_context.get("max_cost"),
            # The checker feedback may echo untrusted content, so the
            # taint survives a retry.
            "untrusted_context": bool(
                worker_context.get(
                    "untrusted_context"
                )
            ),
            "exposed_tools": worker_context.get("exposed_tools"),
            # The plan and its steps already done survive a retry (N7).
            "plan": worker_context.get("plan") or {},
        }
