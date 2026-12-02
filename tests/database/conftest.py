"""
@file tests/database/conftest.py
@description Throwaway PostgreSQL databases for the tests of this folder: the
migrations (ADR-031) and the restore of a backup (ADR-060).

Each database is made next to AEHUB_TEST_POSTGRES_URL and dropped at the
end. The tests skip when no server answers, except in CI, where a skip would
hide a broken migration or restore.
"""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError


@pytest.fixture
def make_database():
    url = make_url(os.getenv("AEHUB_TEST_POSTGRES_URL", ""))

    if not url.drivername.startswith("postgresql"):
        pytest.skip("AEHUB_TEST_POSTGRES_URL is not a PostgreSQL URL.")

    admin = create_engine(url, isolation_level="AUTOCOMMIT", connect_args={"connect_timeout": 2})
    made = []

    def make():
        name = f"aehub_test_{uuid.uuid4().hex[:10]}"
        try:
            with admin.connect() as conn:
                conn.execute(text(f'CREATE DATABASE "{name}"'))
        except OperationalError as exc:
            # In CI the database is there and a missing one is an error, except
            # in the Windows job, whose runner has no PostgreSQL with pgvector
            # (backend-windows: AEHUB_TEST_NO_POSTGRES=1; the Linux job runs these).
            if os.getenv("CI") and os.getenv("AEHUB_TEST_NO_POSTGRES") != "1":
                raise
            pytest.skip(f"PostgreSQL is not reachable: {exc.orig}")
        engine = create_engine(url.set(database=name))
        made.append((name, engine))
        return engine

    yield make

    for name, engine in made:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    admin.dispose()


@pytest.fixture
def empty_database(make_database):
    return make_database()
