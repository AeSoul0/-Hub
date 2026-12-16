"""
@file backend/app/runtime/audit_chain.py
@description Append-only, tamper-evident audit writes.

Every AuditLog row is written together with an AuditChainLink holding

    record_hash = SHA-256(prev_hash || canonical(row))

in the same transaction. Editing, deleting or reordering a row breaks the
chain from that point on, which verify_audit_chain() reports.

Signed checkpoints (Z5, ADR-064): the hashes alone do not stop someone with
write access to the database from rewriting every row and recomputing every
hash. So every CHECKPOINT_EVERY links the link also carries an HMAC of its
seq and record_hash under a key that is never in the database: derived from
AEHUB_VAULT_KEY (Docker, from the launcher), or AEHUB_AUDIT_KEY in the OS
keyring (desktop app). A rewritten chain cannot carry valid checkpoints after
the first rewritten row. Each checkpoint is also written to the backend log,
outside the database.
"""

from __future__ import annotations

import functools
import hashlib
import hmac
import json
import logging
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DBSession

from app.core.clock import as_utc, utc_now
from app.domain.models.audit import AuditChainLink, AuditLog

logger = logging.getLogger(__name__)

GENESIS_HASH = "0" * 64
CHECKPOINT_EVERY = 100
AUDIT_KEY = "AEHUB_AUDIT_KEY"

# Serializes writers in this process; the primary key on seq catches a
# concurrent writer in another process, which is then retried.
_CHAIN_LOCK = threading.Lock()
_MAX_APPEND_ATTEMPTS = 3

_HASHED_FIELDS = (
    "id",
    "timestamp",
    "session_id",
    "run_id",
    "tool_call_id",
    "principal_id",
    "workspace_id",
    "tool_name",
    "risk",
    "arguments_hash",
    "decision",
    "success",
    "execution_result",
    "duration",
    "error",
)


def _canonical(record: AuditLog) -> str:
    payload = {}

    for field in _HASHED_FIELDS:
        value = getattr(record, field)
        if isinstance(value, datetime):
            # Always the form the chain began with, UTC without zone: the
            # records written before the dates carried their zone (Z4) keep
            # their hash.
            value = as_utc(value).replace(tzinfo=None).isoformat()
        payload[field] = value

    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )


def compute_record_hash(prev_hash: str, record: AuditLog) -> str:
    return hashlib.sha256((prev_hash + _canonical(record)).encode("utf-8")).hexdigest()


def _derive(material: bytes) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(), length=32, salt=None, info=b"aehub audit checkpoints"
    ).derive(material)


@functools.lru_cache(maxsize=1)
def checkpoint_key() -> Optional[bytes]:
    """The checkpoints' key, never stored in the database; None when there is none."""
    from app.core import vault

    try:
        vault_key = vault._key()
    except vault.VaultError:
        vault_key = None
    if vault_key:
        return _derive(vault_key)

    from app.desktop.launch import secret_store

    store = secret_store()
    if store is None:
        return None
    value = store.get(AUDIT_KEY)
    if not value:
        import secrets

        value = secrets.token_urlsafe(32)
        store.set(AUDIT_KEY, value)
    return _derive(value.encode("utf-8"))


def checkpoint_mac(key: bytes, seq: int, record_hash: str) -> str:
    return hmac.new(key, f"{seq}:{record_hash}".encode("ascii"), hashlib.sha256).hexdigest()


def append_audit_record(db: DBSession, **fields: Any) -> str:
    """
    Persist one AuditLog row and its chain link atomically.

    Raises on failure: callers decide whether a failed audit write blocks
    the action (the ToolGateway fails closed).
    """
    with _CHAIN_LOCK:
        for attempt in range(_MAX_APPEND_ATTEMPTS):
            record = AuditLog(
                id=str(uuid.uuid4()),
                timestamp=utc_now(),
                **fields,
            )

            last = db.query(AuditChainLink).order_by(AuditChainLink.seq.desc()).first()

            prev_hash = last.record_hash if last else GENESIS_HASH
            seq = (last.seq + 1) if last else 1

            db.add(record)

            try:
                # Flush first so column defaults are part of the hash.
                db.flush()
                record_hash = compute_record_hash(prev_hash, record)
                key = checkpoint_key() if seq % CHECKPOINT_EVERY == 0 else None
                db.add(
                    AuditChainLink(
                        seq=seq,
                        audit_id=record.id,
                        prev_hash=prev_hash,
                        record_hash=record_hash,
                        checkpoint_mac=checkpoint_mac(key, seq, record_hash) if key else None,
                    )
                )
                db.commit()
                if key:
                    logger.info("Audit checkpoint: seq %d, hash %s (signed)", seq, record_hash)
            except IntegrityError:
                db.rollback()
                if attempt == _MAX_APPEND_ATTEMPTS - 1:
                    raise
                continue

            return record.id

    raise RuntimeError("Audit chain append failed.")


@dataclass
class ChainVerification:
    valid: bool
    checked: int
    broken_at_seq: Optional[int] = None
    reason: Optional[str] = None
    # The last record covered by a valid signed checkpoint.
    signed_through: Optional[int] = None


def verify_audit_chain(db: DBSession) -> ChainVerification:
    """
    Walk the chain from the genesis link and recompute every hash.
    """
    prev_hash = GENESIS_HASH
    expected_seq = 1
    checked = 0
    key = checkpoint_key()
    signed_through: Optional[int] = None

    links = db.query(AuditChainLink).order_by(AuditChainLink.seq.asc()).all()

    for link in links:
        if link.seq != expected_seq:
            return ChainVerification(False, checked, expected_seq, "missing link", signed_through)

        if link.prev_hash != prev_hash:
            return ChainVerification(False, checked, link.seq, "prev_hash mismatch", signed_through)

        record = db.query(AuditLog).filter(AuditLog.id == link.audit_id).first()

        if record is None:
            return ChainVerification(False, checked, link.seq, "audit row deleted", signed_through)

        if compute_record_hash(prev_hash, record) != link.record_hash:
            return ChainVerification(False, checked, link.seq, "audit row modified", signed_through)

        if key is not None and link.checkpoint_mac:
            if not hmac.compare_digest(
                link.checkpoint_mac, checkpoint_mac(key, link.seq, link.record_hash)
            ):
                return ChainVerification(
                    False, checked, link.seq, "checkpoint signature invalid", signed_through
                )
            signed_through = link.seq
        elif key is not None and link.seq % CHECKPOINT_EVERY == 0 and signed_through is not None:
            # After the first signed checkpoint, none may be missing: a chain
            # rewritten from here on would have lost them.
            return ChainVerification(
                False, checked, link.seq, "checkpoint signature missing", signed_through
            )

        prev_hash = link.record_hash
        expected_seq += 1
        checked += 1

    return ChainVerification(True, checked, signed_through=signed_through)


__all__ = [
    "CHECKPOINT_EVERY",
    "ChainVerification",
    "checkpoint_key",
    "checkpoint_mac",
    "GENESIS_HASH",
    "append_audit_record",
    "compute_record_hash",
    "verify_audit_chain",
]
