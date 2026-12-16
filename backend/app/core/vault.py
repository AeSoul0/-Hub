"""
@file backend/app/core/vault.py
@description Where keys changed from the Control Plane are kept (Z5, ADR-059).

In the desktop app the OS keyring keeps them (app.desktop.launch). With
Docker (the Windows launcher) the backend cannot write the keyring of the
PC, so it keeps them in the database, encrypted:
- AES-256-GCM, a new random nonce for every value, the key's name as
  associated data (a value cannot be moved to another name);
- under AEHUB_VAULT_KEY, which the launcher creates and keeps in the OS
  keyring with the other keys, and hands to the backend at every start. It
  is never in the database, so a copy of the database reads nothing.

At startup the keys kept here are put in the environment, over the ones the
launcher passed: they are newer, since they were changed after the setup.
"""

from __future__ import annotations

import base64
import binascii
import logging
import os
import secrets
from typing import TYPE_CHECKING, Dict, List, Optional

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

if TYPE_CHECKING:
    from app.desktop.launch import SecretStore

logger = logging.getLogger(__name__)

VAULT_KEY = "AEHUB_VAULT_KEY"
NONCE_BYTES = 12


class VaultError(RuntimeError):
    pass


def new_vault_key() -> str:
    """A new key for the vault, as the launcher stores it."""
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")


def _key() -> Optional[bytes]:
    value = os.getenv(VAULT_KEY, "").strip()
    if not value:
        return None
    try:
        key = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except (binascii.Error, ValueError):
        key = b""
    if len(key) != 32:
        raise VaultError(f"{VAULT_KEY} is not a valid key: run python scripts/aehub.py setup.")
    return key


def seal(name: str, value: str, key: bytes) -> bytes:
    nonce = secrets.token_bytes(NONCE_BYTES)
    return nonce + AESGCM(key).encrypt(nonce, value.encode("utf-8"), name.encode("utf-8"))


def unseal(name: str, sealed: bytes, key: bytes) -> str:
    try:
        return (
            AESGCM(key)
            .decrypt(sealed[:NONCE_BYTES], sealed[NONCE_BYTES:], name.encode("utf-8"))
            .decode("utf-8")
        )
    except InvalidTag as exc:
        raise VaultError(f"{name} cannot be read with this {VAULT_KEY}.") from exc


class VaultStore:
    """The SecretStore of the Docker stack: the vault_secrets table."""

    name = "vault"

    def __init__(self, key: bytes) -> None:
        self._key = key

    def get(self, name: str) -> Optional[str]:
        from app.core.db import SessionLocal
        from app.domain.models.vault import VaultSecret

        with SessionLocal() as db:
            row = db.get(VaultSecret, name)
            return unseal(name, row.sealed, self._key) if row else None

    def set(self, name: str, value: str) -> None:
        from app.core.db import SessionLocal
        from app.domain.models.vault import VaultSecret

        with SessionLocal() as db:
            row = db.get(VaultSecret, name)
            if row is None:
                db.add(VaultSecret(name=name, sealed=seal(name, value, self._key)))
            else:
                row.sealed = seal(name, value, self._key)
            db.commit()

    def all(self) -> Dict[str, str]:
        from app.core.db import SessionLocal
        from app.domain.models.vault import VaultSecret

        with SessionLocal() as db:
            rows = db.query(VaultSecret).all()
            return {row.name: unseal(row.name, row.sealed, self._key) for row in rows}


def vault_store() -> Optional[VaultStore]:
    """The vault, when the launcher gave it its key; None otherwise."""
    key = _key()
    return VaultStore(key) if key else None


def key_store() -> Optional[SecretStore]:
    """
    Where a key changed from the Control Plane is kept: the OS keyring in
    the desktop app, the vault with Docker, nowhere otherwise.
    """
    from app.desktop.launch import desktop_mode, secret_store

    if desktop_mode():
        return secret_store()
    try:
        return vault_store()
    except VaultError as exc:
        logger.warning("%s", exc)
        return None


def load_into_environment() -> List[str]:
    """
    At startup: the keys kept in the vault, over the environment. Returns
    their names. A key that cannot be read is left out, with a warning.
    """
    from app.core.config import settings

    try:
        store = vault_store()
    except VaultError as exc:
        logger.warning("%s", exc)
        return []
    if store is None:
        return []
    try:
        values = store.all()
    except VaultError as exc:
        logger.warning("The keys changed from the Control Plane cannot be read: %s", exc)
        return []
    for name, value in values.items():
        os.environ[name] = value
        if name == "AEHUB_SECRET_KEY":
            settings.AEHUB_SECRET_KEY = value
    return sorted(values)


__all__ = [
    "VAULT_KEY",
    "VaultError",
    "VaultStore",
    "key_store",
    "load_into_environment",
    "new_vault_key",
    "seal",
    "unseal",
    "vault_store",
]
