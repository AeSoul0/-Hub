"""
@file backend/app/domain/models/audit.py
@description Audit models: the audit log, its hash chain and the approval records of HIGH tool calls.
"""
import uuid
from sqlalchemy import Column, String, Boolean, Integer, Text

from app.domain.models.identity import Base
from app.core.clock import UTCDateTime, utc_now

class AuditLog(Base):
    """
    Immutable audit record for tool executions and system actions.
    Enforces M2 observability requirement.
    """
    __tablename__ = "audit_logs"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    timestamp = Column(UTCDateTime, default=utc_now, nullable=False)
    session_id = Column(String, nullable=False, index=True)
    run_id = Column(String, nullable=True)
    tool_call_id = Column(String, nullable=True)
    principal_id = Column(String, nullable=False)
    workspace_id = Column(String, nullable=False)
    tool_name = Column(String, nullable=False)
    risk = Column(String, nullable=False, default="low")
    arguments_hash = Column(String, nullable=True)
    decision = Column(String, nullable=True)
    success = Column(Boolean, nullable=False)
    execution_result = Column(Text, nullable=True)
    duration = Column(String, nullable=True)
    error = Column(Text, nullable=True)

class AuditChainLink(Base):
    """
    Tamper-evident hash chain over AuditLog rows.

    Each link stores the SHA-256 of its audit row chained to the previous
    link, so editing or deleting a row breaks every later hash. The chain
    lives in its own table, as was the rule before migrations (D1,
    ADR-031): since then a schema change is an Alembic revision.
    """
    __tablename__ = "audit_chain"

    seq = Column(Integer, primary_key=True, autoincrement=False)
    audit_id = Column(String, nullable=False, unique=True, index=True)
    prev_hash = Column(String(64), nullable=False)
    record_hash = Column(String(64), nullable=False)
    # Every CHECKPOINT_EVERY links: HMAC of seq and record_hash under a key
    # that is never in the database (ADR-064), so a chain rewritten with
    # recomputed hashes cannot carry valid checkpoints.
    checkpoint_mac = Column(String(64), nullable=True)

class ApprovalRecord(Base):
    """One approval request of a HIGH tool call, bound to its arguments' hash, and its decision."""
    __tablename__ = "approvals"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    run_id = Column(String, nullable=True)
    session_id = Column(String, nullable=False)
    workspace_id = Column(String, nullable=False)
    tool = Column(String, nullable=False)
    arguments_hash = Column(String, nullable=False)
    risk = Column(String, nullable=False, default="low")
    requested_by = Column(String, nullable=False)
    requested_at = Column(UTCDateTime, default=utc_now, nullable=False)
    expires_at = Column(UTCDateTime, nullable=False)
    decision = Column(String, nullable=True)
    decided_by = Column(String, nullable=True)
    decided_at = Column(UTCDateTime, nullable=True)
