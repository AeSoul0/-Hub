"""
@file backend/app/domain/models/audit.py
@description Audit models: the audit log, its hash chain and the approval records of HIGH tool calls.
"""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, Integer, String, Text, false
from sqlalchemy.orm import Mapped, mapped_column

from app.core.clock import UTCDateTime, utc_now
from app.domain.models.identity import Base


class AuditLog(Base):
    """
    Immutable audit record for tool executions and system actions.
    Enforces M2 observability requirement.
    """

    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    timestamp: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, nullable=False)
    session_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    run_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    tool_call_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    principal_id: Mapped[str] = mapped_column(String, nullable=False)
    workspace_id: Mapped[str] = mapped_column(String, nullable=False)
    tool_name: Mapped[str] = mapped_column(String, nullable=False)
    risk: Mapped[str] = mapped_column(String, nullable=False, default="low")
    arguments_hash: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    decision: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    execution_result: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    duration: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class AuditChainLink(Base):
    """
    Tamper-evident hash chain over AuditLog rows.

    Each link stores the SHA-256 of its audit row chained to the previous
    link, so editing or deleting a row breaks every later hash. The chain
    lives in its own table, as was the rule before migrations (D1,
    ADR-031): since then a schema change is an Alembic revision.
    """

    __tablename__ = "audit_chain"

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    audit_id: Mapped[str] = mapped_column(String, nullable=False, unique=True, index=True)
    prev_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    record_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # Every CHECKPOINT_EVERY links: HMAC of seq and record_hash under a key
    # that is never in the database (ADR-064), so a chain rewritten with
    # recomputed hashes cannot carry valid checkpoints.
    checkpoint_mac: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)


class ApprovalRecord(Base):
    """One approval request of a HIGH tool call, bound to its arguments' hash, and its decision."""

    __tablename__ = "approvals"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    run_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    session_id: Mapped[str] = mapped_column(String, nullable=False)
    workspace_id: Mapped[str] = mapped_column(String, nullable=False)
    tool: Mapped[str] = mapped_column(String, nullable=False)
    arguments_hash: Mapped[str] = mapped_column(String, nullable=False)
    risk: Mapped[str] = mapped_column(String, nullable=False, default="low")
    requires_screen: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    requested_by: Mapped[str] = mapped_column(String, nullable=False)
    requested_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    decision: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    decided_by: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
