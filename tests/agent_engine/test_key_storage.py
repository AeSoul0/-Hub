"""
@file tests/agent_engine/test_key_storage.py
@description Z5 (ADR-057): the access key leaves no trace in the database,
and a short key is warned about at startup.
"""

from __future__ import annotations

from app.api import auth as auth_api
from app.core.config import settings


def test_the_database_keeps_no_hash_of_the_key():
    import hashlib

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.core.db import Base
    from app.domain.models.identity import Session, User, Workspace, WorkspaceMembership

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    tables = [User.__table__, Workspace.__table__, WorkspaceMembership.__table__, Session.__table__]
    Base.metadata.create_all(engine, tables=tables)

    with sessionmaker(bind=engine)() as db:
        assert auth_api.open_admin_session(db)
        stored = db.query(User).filter(User.username == "admin").one().hashed_password

    assert stored == auth_api.NO_PASSWORD
    assert stored != hashlib.sha256(settings.AEHUB_SECRET_KEY.encode()).hexdigest()


def test_a_short_key_is_warned_about():
    from app.core.security import is_short_access_key

    assert is_short_access_key("password")
    assert is_short_access_key(None)
    assert not is_short_access_key("x" * 43)
