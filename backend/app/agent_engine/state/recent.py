"""
@file backend/app/agent_engine/state/recent.py
@description Finds the latest top-level run owned by the authenticated caller.
Only lifecycle metadata is exposed to models. An explicit retry can recover
the original task from the same authorized record.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy.exc import SQLAlchemyError

from app.agent_engine.checker import PROVIDER_ERROR_MESSAGE
from app.agent_engine.state.manager import _load_snapshot
from app.contracts.attachments import Attachment
from app.contracts.models import AgentRunStatus
from app.domain.models.runtime_state import AgentRun as DbAgentRun


@dataclass(frozen=True)
class RecentRun:
    run_id: str
    session_id: str
    status: AgentRunStatus
    description: str | None
    role: str | None
    checker_failed: bool
    checker_provider_error: bool
    attachments: list[Attachment]
    evidence: str = ""

    def summary(self) -> str:
        run_id = self.run_id if re.fullmatch(r"[A-Za-z0-9_-]{1,80}", self.run_id) else "unavailable"
        verdict = ""
        if self.checker_provider_error:
            verdict = " The independent checker provider could not evaluate the result."
        elif self.checker_failed:
            verdict = " The independent checker failed."
        return f"Latest earlier run in ÆHub: {run_id}. Status when this run started: {self.status.value}.{verdict}"


def _recovery_evidence(
    row: DbAgentRun,
    snapshot: dict[str, Any],
    state: dict[str, Any],
    context: dict[str, Any],
) -> str:
    errors = snapshot.get("errors")
    last_error = errors[-1] if isinstance(errors, list) and errors else None
    reason = row.error or state.get("last_feedback") or last_error
    lines = [f"Run status: {row.status}. Attempts: {snapshot.get('task_attempts', 0)}."]
    if isinstance(reason, str) and reason:
        lines.append(f"Recorded error: {reason[:1000]}")
    else:
        lines.append("No error message was recorded.")

    observations = context.get("observations")
    if isinstance(observations, list):
        # Include earlier persisted changes as well as the most recent failures.
        relevant = [item for item in observations if isinstance(item, dict)]
        changes = [
            item for item in relevant if item.get("modified_file") and item.get("succeeded", True)
        ][:5]
        selected = [*changes, *(item for item in relevant[-6:] if item not in changes)]
        for item in selected:
            succeeded = item.get("succeeded", True)
            tool = str(item.get("tool_name") or "tool")[:100]
            line = f"{tool}: {'succeeded' if succeeded else 'failed'}"
            if item.get("modified_file"):
                line += f" ({str(item['modified_file'])[:200]})"
            if not succeeded and item.get("content"):
                line += f". {str(item['content'])[:250]}"
            lines.append(line)
    return "\n".join(lines)


def latest_run(
    principal_id: str,
    workspace_id: str,
    *,
    recovery: bool = False,
    failed_only: bool = False,
) -> RecentRun | None:
    from app.core.db import SessionLocal

    with SessionLocal() as db:
        query = db.query(DbAgentRun).filter(DbAgentRun.principal_id == principal_id)
        if failed_only:
            query = query.filter(DbAgentRun.status == AgentRunStatus.FAILED.value)
        rows = query.order_by(DbAgentRun.created_at.desc(), DbAgentRun.id.desc()).yield_per(20)
        for row in rows:
            try:
                snapshot = _load_snapshot(row)
                status = AgentRunStatus(row.status)
            except ValueError:
                continue
            if snapshot.get("workspace_id") != workspace_id or snapshot.get("parent_run_id"):
                continue

            state = snapshot.get("current_state")
            state = state if isinstance(state, dict) else {}
            context = state.get("worker_context")
            context = context if isinstance(context, dict) else {}
            task = context.get("task")
            recovery_context = task.get("recovery") if isinstance(task, dict) else None
            if (
                recovery
                and isinstance(recovery_context, dict)
                and recovery_context.get("mode") == "analyze"
            ):
                continue
            description = task.get("description") if isinstance(task, dict) else None
            role = task.get("role") if isinstance(task, dict) else None
            attachments = task.get("attachments") if isinstance(task, dict) else None
            metadata = snapshot.get("metadata") or {}
            return RecentRun(
                run_id=row.id,
                session_id=row.session_id,
                status=status,
                description=description if isinstance(description, str) else None,
                role=role if isinstance(role, str) else None,
                checker_failed=isinstance(metadata, dict)
                and metadata.get("checker_failed") is True,
                checker_provider_error=row.error == PROVIDER_ERROR_MESSAGE,
                attachments=attachments if isinstance(attachments, list) else [],
                evidence=_recovery_evidence(row, snapshot, state, context) if recovery else "",
            )
    return None


def previous_run_summary(principal_id: str, workspace_id: str) -> str:
    try:
        previous = latest_run(principal_id, workspace_id)
    except SQLAlchemyError:
        return ""
    return previous.summary() if previous else ""
