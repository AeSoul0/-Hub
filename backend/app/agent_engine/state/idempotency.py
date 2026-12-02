"""
@file backend/app/agent_engine/state/idempotency.py
@description Durable idempotency state management for tool executions.

This module stores idempotency results in PostgreSQL and provides deterministic
cache lookup semantics for the Tool Gateway.

Security and reliability invariants:
- Idempotency keys must be non-empty.
- Results are serialized as JSON whenever possible.
- Expired records are removed before returning a cache miss.
- Cache lookup never executes the underlying tool.
- Result persistence happens only after successful execution.
- Claim before execution (Z5, ADR-064): the Tool Gateway inserts a PENDING
  row for the key before running the tool. The key is the primary key, so of
  two concurrent calls with the same key only one inserts it and runs; the
  other waits for its result. A claim has a lease: one left by a crashed
  process expires and can be taken again. A failed or cancelled run
  releases its claim.
"""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any, Optional, Tuple

from sqlalchemy.exc import IntegrityError

from app.core.db import SessionLocal
from app.domain.models.runtime_state import IdempotencyKey
from app.core.clock import utc_now


DEFAULT_TTL = timedelta(days=7)
CLAIM_LEASE = timedelta(minutes=15)
# Never valid JSON, so never a stored result.
PENDING = "<pending>"

CLAIMED = "claimed"
DONE = "done"
BUSY = "busy"


class IdempotencyManager:
    """
    Manage durable tool-execution idempotency records.
    """

    @classmethod
    def save_result(
        cls,
        idem_key: str,
        result: Any,
        ttl: timedelta = DEFAULT_TTL,
    ) -> None:
        """
        Persist an execution result for a non-empty idempotency key.
        """
        cls._validate_key(idem_key)

        if ttl.total_seconds() <= 0:
            raise ValueError("ttl must be greater than zero")

        serialized = json.dumps(
            result,
            ensure_ascii=False,
            default=str,
        )

        expires_at = utc_now() + ttl

        with SessionLocal() as db:
            record = (
                db.query(IdempotencyKey)
                .filter(IdempotencyKey.key == idem_key)
                .first()
            )

            if record is None:
                record = IdempotencyKey(
                    key=idem_key,
                    result=serialized,
                    expires_at=expires_at,
                )
                db.add(record)
            else:
                record.result = serialized
                record.expires_at = expires_at

            db.commit()

    @classmethod
    def claim(cls, idem_key: str, lease: timedelta = CLAIM_LEASE) -> Tuple[str, Optional[Any]]:
        """
        (CLAIMED, None): this caller runs the tool; (DONE, result): another
        already did; (BUSY, None): another is running it now.
        """
        cls._validate_key(idem_key)

        for _ in range(3):
            with SessionLocal() as db:
                db.add(IdempotencyKey(key=idem_key, result=PENDING, expires_at=utc_now() + lease))
                try:
                    db.commit()
                    return CLAIMED, None
                except IntegrityError:
                    db.rollback()

                record = db.query(IdempotencyKey).filter(IdempotencyKey.key == idem_key).first()
                if record is None:
                    continue
                if record.expires_at <= utc_now():
                    # A result past its time, or a claim whose process died.
                    db.delete(record)
                    db.commit()
                    continue
                if record.result == PENDING:
                    return BUSY, None
                try:
                    return DONE, json.loads(record.result)
                except (TypeError, json.JSONDecodeError):
                    db.delete(record)
                    db.commit()
                    continue

        return BUSY, None

    @classmethod
    def release(cls, idem_key: str) -> None:
        """Drop this key's claim, if it is still pending (the run failed or was cancelled)."""
        cls._validate_key(idem_key)

        with SessionLocal() as db:
            (
                db.query(IdempotencyKey)
                .filter(IdempotencyKey.key == idem_key, IdempotencyKey.result == PENDING)
                .delete(synchronize_session=False)
            )
            db.commit()

    @classmethod
    def get_result(
        cls,
        idem_key: str,
    ) -> Optional[Any]:
        """
        Return a cached result or None when the key is absent or expired.
        """
        cls._validate_key(idem_key)

        with SessionLocal() as db:
            record = (
                db.query(IdempotencyKey)
                .filter(IdempotencyKey.key == idem_key)
                .first()
            )

            if record is None:
                return None

            if record.expires_at <= utc_now():
                db.delete(record)
                db.commit()
                return None

            if record.result == PENDING:
                # Being run now: no result yet, and the claim stays.
                return None

            try:
                return json.loads(record.result)
            except (TypeError, json.JSONDecodeError):
                # Corrupt cache entries are never treated as valid results.
                db.delete(record)
                db.commit()
                return None

    @classmethod
    def delete(cls, idem_key: str) -> None:
        """
        Delete one durable idempotency record.
        """
        cls._validate_key(idem_key)

        with SessionLocal() as db:
            (
                db.query(IdempotencyKey)
                .filter(IdempotencyKey.key == idem_key)
                .delete(synchronize_session=False)
            )
            db.commit()

    @staticmethod
    def _validate_key(idem_key: str) -> None:
        """
        Reject empty or whitespace-only idempotency keys.
        """
        if not idem_key or not idem_key.strip():
            raise ValueError("idem_key is required")


__all__ = [
    "BUSY",
    "CLAIMED",
    "CLAIM_LEASE",
    "DEFAULT_TTL",
    "DONE",
    "IdempotencyManager",
    "PENDING",
]