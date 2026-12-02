"""
@file tests/database/test_backup_restore.py
@description Z5 (ADR-060): the restore drill, on PostgreSQL with pgvector.

A database at head is filled with rows of every kind of column (text, dates,
enums, binary vault values, embeddings), backed up, and restored into a new
empty database at head: every row comes back the same, the sessions do not.
"""

from __future__ import annotations

from sqlalchemy.orm import sessionmaker

from app.api.auth import open_admin_session
from app.core.migrations import head_revision, upgrade_database
from app.domain.models import AppSetting, Base, MemoryChunk, Session
from app.domain.models.vault import VaultSecret
from app.system import backup

PASSPHRASE = "prova di ripristino in CI"


def _rows(engine):
    with engine.connect() as connection:
        return {
            table.name: sorted(
                (
                    {key: backup._plain(value) for key, value in row._mapping.items()}
                    for row in connection.execute(table.select())
                ),
                key=repr,
            )
            for table in Base.metadata.sorted_tables
            if table.name not in backup.SKIPPED
        }


def test_a_backup_restores_into_a_new_database(make_database):
    source = make_database()
    upgrade_database(source)
    with sessionmaker(bind=source)() as db:
        open_admin_session(db)
        db.add(AppSetting(key="AEHUB_MONTHLY_BUDGET", value="30", updated_by="owner"))
        db.add(VaultSecret(name="GROQ_API_KEY", sealed=bytes(range(60))))
        db.add(
            MemoryChunk(
                workspace_id="default-workspace",
                principal_id="owner",
                kind="fact",
                content="Il gatto si chiama Luna.",
                content_hash="a" * 64,
                embedding=[0.25] * 384,
                embedder="test",
            )
        )
        db.commit()

    with source.connect() as connection:
        data = backup.create_backup(connection, PASSPHRASE, head_revision(), n=2**14)

    target = make_database()
    upgrade_database(target)
    with target.begin() as connection:
        restored = backup.restore_backup(connection, data, PASSPHRASE, head_revision())

    assert restored["memory_chunks"] == 1 and restored["vault_secrets"] == 1
    assert _rows(target) == _rows(source)
    with sessionmaker(bind=target)() as db:
        assert db.query(Session).count() == 0
