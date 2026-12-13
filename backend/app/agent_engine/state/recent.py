"""
@file backend/app/agent_engine/state/recent.py
@description Finds the latest top-level run owned by the authenticated caller.
Only lifecycle metadata is exposed to models. An explicit retry can recover
the original task from the same authorized record.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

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

    def summary(self) -> str:
        run_id = self.run_id if re.fullmatch(r"[A-Za-z0-9_-]{1,80}", self.run_id) else "unavailable"
        verdict = ""
        if self.checker_provider_error:
            verdict = " The independent checker provider could not evaluate the result."
        elif self.checker_failed:
            verdict = " The independent checker failed."
        return f"Latest earlier run in ÆHub: {run_id}. Status when this run started: {self.status.value}.{verdict}"


def latest_run(principal_id: str, workspace_id: str) -> RecentRun | None:
    from app.core.db import SessionLocal

    with SessionLocal() as db:
        rows = (
            db.query(DbAgentRun)
            .filter(DbAgentRun.principal_id == principal_id)
            .order_by(DbAgentRun.created_at.desc(), DbAgentRun.id.desc())
            .yield_per(20)
        )
        for row in rows:
            try:
                snapshot = _load_snapshot(row)
                status = AgentRunStatus(row.status)
            except ValueError:
                continue
            if snapshot.get("workspace_id") != workspace_id or snapshot.get("parent_run_id"):
                continue

            state = snapshot.get("current_state")
            context = state.get("worker_context") if isinstance(state, dict) else None
            task = context.get("task") if isinstance(context, dict) else None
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
                checker_failed=isinstance(metadata, dict) and metadata.get("checker_failed") is True,
                checker_provider_error=row.error == PROVIDER_ERROR_MESSAGE,
                attachments=attachments if isinstance(attachments, list) else [],
            )
    return None


def previous_run_summary(principal_id: str, workspace_id: str) -> str:
    try:
        previous = latest_run(principal_id, workspace_id)
    except SQLAlchemyError:
        return ""
    return previous.summary() if previous else ""
