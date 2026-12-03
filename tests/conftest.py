"""
@file tests/conftest.py
@description Test-only environment defaults.

Settings() fails closed when secrets are missing, which is the correct
production behaviour. Unit tests must not need real credentials, so this
module provides placeholder values before any app module is imported.
Values already present in the environment (e.g. from CI) always win.
"""
import os

_TEST_ENV_DEFAULTS = {
    "AEHUB_SECRET_KEY": "test-only-secret-key",
    "POSTGRES_URL": "postgresql://aehub_user:password@localhost:5432/aehub_db",
    "REDIS_URL": "redis://localhost:6379/0",
    # Spec 4.1: the Critic must differ from the Implementer, or the engine
    # refuses to start.
    "AEHUB_CHECKER_MODEL": "test-only-critic-model",
    # Long-term memory needs the database; tests that exercise it enable it
    # explicitly against their own store. The hash embedder needs no model
    # download.
    "AEHUB_MEMORY_ENABLED": "0",
    "AEHUB_EMBEDDER": "hash",
    # TestClient sends Host: testserver; the API answers only to the host
    # names it knows (ADR-020).
    "AEHUB_ALLOWED_HOSTS": "testserver",
    # No test downloads speech models; voice tests install fake engines.
    "AEHUB_VOICE": "off",
    # The skill index lives in memory: no test writes ~/.cache. Tool
    # selection is a defense layer of its own: off here, so every other layer
    # (provenance, approvals, delegation) is tested alone; its own tests and
    # the eval gate turn it on.
    "AEHUB_SKILL_INDEX_PATH": ":memory:",
    "AEHUB_TOOL_SELECTION": "off",
}

for _key, _value in _TEST_ENV_DEFAULTS.items():
    os.environ.setdefault(_key, _value)

# Some legacy test modules overwrite POSTGRES_URL at import time; tests that
# need the real database read this snapshot instead.
os.environ.setdefault("AEHUB_TEST_POSTGRES_URL", os.environ["POSTGRES_URL"])


# ==============================================================================
# WINDOWS: CONNECTIONS FINISH CLOSING BEFORE THE TEST'S LOOP ENDS (Z10)
# ==============================================================================

import asyncio  # noqa: E402
import gc  # noqa: E402
import inspect  # noqa: E402
import sys  # noqa: E402

import pytest  # noqa: E402

# On Windows (Proactor) a closed connection finishes closing on a later turn
# of the loop, when the system confirms the cancelled read. pytest-asyncio
# closes each test's loop as the test returns: a connection the test closed
# last is then reported as left open when it is collected, in whatever test
# runs at that moment (warnings are errors, ADR-078). The backend's loop lives
# on, so the product never needs this. AEHUB_TEST_PROACTOR_PAUSE=1 turns the
# pause on elsewhere too, to try it.
PROACTOR_CLOSING_SECONDS = 0.2


@pytest.fixture
async def _proactor_closes_connections():
    yield
    await asyncio.sleep(PROACTOR_CLOSING_SECONDS)


@pytest.fixture
def _collect_garbage():
    yield
    # Anything the test left open is reported now, in this test, not in
    # whichever later test the garbage collector happens to run in.
    gc.collect()


def pytest_collection_modifyitems(config, items):
    if sys.platform != "win32" and not os.getenv("AEHUB_TEST_PROACTOR_PAUSE"):
        return
    for item in items:
        if inspect.iscoroutinefunction(getattr(item, "function", None)):
            # First in, so last out: the pause runs after the test's own
            # fixtures are undone (a test may stop the clock with monkeypatch).
            item.fixturenames.insert(0, "_proactor_closes_connections")
        if hasattr(item, "fixturenames"):
            item.fixturenames.insert(0, "_collect_garbage")
