"""
@file backend/app/system/backup.py
@description Encrypted backup of the database and its restore (Z5, ADR-060).

One file, made from SISTEMA and protected by a passphrase the owner chooses:

    AEHUB-BACKUP\\n
    <header: one line of JSON>\\n
    <AES-256-GCM ciphertext of the gzipped rows>

- the key comes from the passphrase through scrypt (N=2^17, r=8, p=1, a
  random salt): every guess costs about 128 MB and a third of a second;
- AES-256-GCM with a random nonce, the magic line and the header as
  associated data: a changed byte anywhere, or a wrong passphrase, and the
  file is refused whole, never restored in part;
- inside, every table of the models but the sessions; the vault's keys
  (ADR-059) stay sealed under AEHUB_VAULT_KEY inside it too.

A restore replaces every table in one transaction, only from a backup of
the same schema revision, and closes every session: whoever is signed in
signs in again.
"""

from __future__ import annotations

import base64
import enum
import gzip
import json
import secrets
from datetime import datetime
from typing import Any, Dict, List, Optional

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from sqlalchemy import DateTime, LargeBinary, Table
from sqlalchemy.engine import Connection

from app.core.clock import utc_now

MAGIC = b"AEHUB-BACKUP\n"
FORMAT = 1
SCRYPT_N = 2**17
SCRYPT_R = 8
SCRYPT_P = 1
MIN_PASSPHRASE = 12
MAX_BACKUP_BYTES = 256 * 1024 * 1024
# Signed-in sessions never travel in a backup.
SKIPPED = frozenset({"sessions", "refresh_tokens", "device_credentials"})


class BackupError(ValueError):
    """A backup that cannot be made or restored, said to the owner."""


def check_passphrase(passphrase: Any) -> str:
    if not isinstance(passphrase, str) or len(passphrase) < MIN_PASSPHRASE:
        raise BackupError(f"The passphrase must be at least {MIN_PASSPHRASE} characters.")
    return passphrase


def _derive(passphrase: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return Scrypt(salt=salt, length=32, n=n, r=r, p=p).derive(passphrase.encode("utf-8"))


def _tables() -> List[Table]:
    from app.domain.models import Base

    return [table for table in Base.metadata.sorted_tables if table.name not in SKIPPED]


def _plain(value: Any) -> Any:
    """A column value as JSON."""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray, memoryview)):
        return base64.b64encode(bytes(value)).decode("ascii")
    if isinstance(value, enum.Enum):
        return value.value
    if hasattr(value, "tolist"):  # a pgvector embedding (numpy)
        return value.tolist()
    return value


def _typed(column: Any, value: Any) -> Any:
    """A JSON value back as the column takes it."""
    if value is None:
        return None
    kind = column.type
    # UTCDateTime and the like: what counts is the SQL type underneath.
    base = getattr(kind, "impl_instance", kind)
    if isinstance(base, LargeBinary):
        return base64.b64decode(value)
    if isinstance(base, DateTime) and isinstance(value, str):
        return datetime.fromisoformat(value)
    enum_class = getattr(kind, "enum_class", None)
    if enum_class is not None and not isinstance(value, enum_class):
        return enum_class(value)
    return value


def create_backup(
    connection: Connection, passphrase: str, revision: str, n: int = SCRYPT_N
) -> bytes:
    """The encrypted backup of every table but the sessions."""
    check_passphrase(passphrase)
    rows: Dict[str, List[Dict[str, Any]]] = {}
    for table in _tables():
        rows[table.name] = [
            {key: _plain(value) for key, value in row._mapping.items()}
            for row in connection.execute(table.select())
        ]
    payload = gzip.compress(json.dumps({"tables": rows}, ensure_ascii=False).encode("utf-8"))

    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(12)
    header = json.dumps(
        {
            "format": FORMAT,
            "created_at": utc_now().isoformat(),
            "revision": revision,
            "tables": {name: len(table_rows) for name, table_rows in rows.items()},
            "kdf": {
                "name": "scrypt",
                "n": n,
                "r": SCRYPT_R,
                "p": SCRYPT_P,
                "salt": base64.b64encode(salt).decode("ascii"),
            },
            "nonce": base64.b64encode(nonce).decode("ascii"),
        },
        sort_keys=True,
    ).encode("utf-8")
    key = _derive(passphrase, salt, n, SCRYPT_R, SCRYPT_P)
    sealed = AESGCM(key).encrypt(nonce, payload, MAGIC + header)
    return MAGIC + header + b"\n" + sealed


def read_header(data: bytes) -> Dict[str, Any]:
    """The clear part of a backup: when, which revision, how many rows."""
    if not data.startswith(MAGIC) or b"\n" not in data[len(MAGIC) :]:
        raise BackupError("This is not an ÆHub backup.")
    line = data[len(MAGIC) :].split(b"\n", 1)[0]
    try:
        header = json.loads(line)
    except ValueError as exc:
        raise BackupError("This is not an ÆHub backup.") from exc
    if not isinstance(header, dict) or header.get("format") != FORMAT:
        raise BackupError("This backup was made by another version of ÆHub.")
    return header


def open_backup(data: bytes, passphrase: str) -> Dict[str, Any]:
    """The rows of a backup, or BackupError: wrong passphrase or changed file."""
    header = read_header(data)
    line, sealed = data[len(MAGIC) :].split(b"\n", 1)
    kdf = header.get("kdf") or {}
    try:
        salt = base64.b64decode(kdf["salt"])
        nonce = base64.b64decode(header["nonce"])
        n, r, p = int(kdf["n"]), int(kdf["r"]), int(kdf["p"])
    except (KeyError, TypeError, ValueError) as exc:
        raise BackupError("This is not an ÆHub backup.") from exc
    if kdf.get("name") != "scrypt" or not (2**14 <= n <= 2**20) or r != SCRYPT_R or p != SCRYPT_P:
        raise BackupError("This is not an ÆHub backup.")

    key = _derive(passphrase, salt, n, r, p)
    try:
        payload = AESGCM(key).decrypt(nonce, sealed, MAGIC + line)
    except InvalidTag as exc:
        raise BackupError("Wrong passphrase, or the file was changed.") from exc
    content = json.loads(gzip.decompress(payload))
    return {"header": header, "tables": content["tables"]}


def restore_backup(
    connection: Connection, data: bytes, passphrase: str, revision: str
) -> Dict[str, int]:
    """
    Replace every table with the backup's rows, in the caller's transaction.
    Returns the rows restored per table.
    """
    if len(data) > MAX_BACKUP_BYTES:
        raise BackupError("The file is too large for an ÆHub backup.")
    header = read_header(data)
    if header.get("revision") != revision:
        raise BackupError(
            f"This backup is of database version {header.get('revision')}, this ÆHub is at {revision}: "
            "restore it with the ÆHub version that made it."
        )
    content = open_backup(data, passphrase)
    tables = content["tables"]

    from app.domain.models import Base

    # Children first when emptying, parents first when filling.
    for table in reversed(Base.metadata.sorted_tables):
        connection.execute(table.delete())

    restored: Dict[str, int] = {}
    for table in _tables():
        rows: Optional[List[Dict[str, Any]]] = tables.get(table.name)
        if not rows:
            restored[table.name] = 0
            continue
        columns = {column.name: column for column in table.columns}
        values = [
            {name: _typed(columns[name], value) for name, value in row.items() if name in columns}
            for row in rows
        ]
        connection.execute(table.insert(), values)
        restored[table.name] = len(values)
    return restored


__all__ = [
    "BackupError",
    "MAX_BACKUP_BYTES",
    "MIN_PASSPHRASE",
    "check_passphrase",
    "create_backup",
    "open_backup",
    "read_header",
    "restore_backup",
]
