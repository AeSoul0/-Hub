"""
@file backend/app/domain/models/vault.py
@description Keys changed from the Control Plane, encrypted (Z5, ADR-059).

One row per key, keyed by its environment name. The value is AES-256-GCM
ciphertext under AEHUB_VAULT_KEY, which lives in the OS keyring of the PC
and never in the database: a copy of the database alone reads nothing.
"""

from __future__ import annotations

from sqlalchemy import Column, LargeBinary, String

from app.core.clock import UTCDateTime, utc_now
from app.domain.models.identity import Base


class VaultSecret(Base):
    __tablename__ = "vault_secrets"

    name = Column(String(64), primary_key=True)
    # nonce (12 bytes) + ciphertext + tag, bound to the name.
    sealed = Column(LargeBinary, nullable=False)
    updated_at = Column(UTCDateTime, default=utc_now, onupdate=utc_now, nullable=False)


__all__ = ["VaultSecret"]
