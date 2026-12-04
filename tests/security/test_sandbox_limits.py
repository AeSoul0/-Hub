"""
@file tests/security/test_sandbox_limits.py
@description Z5 (ADR-061): the sandbox caps output while it runs, never runs
as root, and removes its container after a timeout or an overflow.

`_run_process` is driven with a local Python process (no Docker needed), so
these tests run everywhere; the container flags are checked on the command.
"""
from __future__ import annotations

import asyncio
import sys
import time

import pytest

from app.workers import sandbox as sandbox_module
from app.workers.sandbox import EphemeralSandboxManager

FLOOD = "import sys\nwhile True: sys.stdout.write('x' * 65536)"


@pytest.fixture
def removed(monkeypatch):
    names = []

    async def remove(name):
        names.append(name)

    monkeypatch.setattr(EphemeralSandboxManager, "_remove_container", staticmethod(remove))
    return names


@pytest.mark.anyio
async def test_a_flood_of_output_is_stopped_at_the_limit(removed):
    manager = EphemeralSandboxManager(max_output_bytes=256 * 1024)
    started = time.monotonic()
    outcome = await manager._run_process([sys.executable, "-c", FLOOD], timeout=20, container="c1")

    assert outcome.overflowed
    assert len(outcome.stdout) == 256 * 1024
    assert time.monotonic() - started < 10, "stopped at the limit, not at the timeout"
    assert removed == ["c1"]

    result = manager._result(outcome)
    assert result.exit_code == 137
    assert "Output stopped" in result.stderr


@pytest.mark.anyio
async def test_stderr_is_capped_too(removed):
    manager = EphemeralSandboxManager(max_output_bytes=64 * 1024)
    code = "import sys\nwhile True: sys.stderr.write('e' * 65536)"
    outcome = await manager._run_process([sys.executable, "-c", code], timeout=20, container="c2")
    assert outcome.overflowed and len(outcome.stderr) == 64 * 1024


@pytest.mark.anyio
async def test_a_timeout_kills_the_process_and_removes_the_container(removed):
    manager = EphemeralSandboxManager()
    outcome = await manager._run_process([sys.executable, "-c", "import time; time.sleep(30)"], timeout=1, container="c3")
    assert outcome.timed_out
    assert removed == ["c3"]
    assert manager._result(outcome).exit_code == 124


@pytest.mark.anyio
async def test_a_normal_run_keeps_its_output_and_exit_code(removed):
    manager = EphemeralSandboxManager()
    code = "import sys; print('ciao'); sys.stderr.write('warn'); sys.exit(3)"
    outcome = await manager._run_process([sys.executable, "-c", code], timeout=20, container="c4")
    result = manager._result(outcome)
    assert (result.stdout.strip(), result.stderr, result.exit_code) == ("ciao", "warn", 3)
    assert removed == [], "docker run --rm removes a container that ended on its own"


def test_the_container_runs_as_nobody_without_network_or_capabilities():
    cmd = EphemeralSandboxManager()._docker_command("aehub-sandbox-x", ["sh", "-c", "id"])
    joined = " ".join(cmd)
    assert f"--user {sandbox_module.SANDBOX_USER}" in joined and sandbox_module.SANDBOX_USER.startswith("65534")
    assert "--name aehub-sandbox-x" in joined
    assert "--network none" in joined
    for flag in ("--read-only", "--cap-drop=ALL", "no-new-privileges", "--rm"):
        assert flag in cmd
    assert cmd[-3:] == ["sh", "-c", "id"]
    # Docker's seccomp filter stays on (ADR-065).
    assert "unconfined" not in joined and "--privileged" not in joined


@pytest.mark.anyio
async def test_a_docker_rm_that_does_not_answer_is_killed_not_left_behind(monkeypatch):
    """CI-003: a slow `docker rm -f` left its process running; Python warned later, in another test."""
    sandbox = sandbox_module
    started = []
    real_exec = asyncio.create_subprocess_exec

    async def hanging_docker(*command, **options):
        process = await real_exec(sys.executable, "-c", "import time; time.sleep(30)", **options)
        started.append(process)
        return process

    monkeypatch.setattr(sandbox.asyncio, "create_subprocess_exec", hanging_docker)
    monkeypatch.setattr(sandbox, "REMOVE_TIMEOUT_SECONDS", 0.5)

    began = time.monotonic()
    await EphemeralSandboxManager._remove_container("c5")

    assert len(started) == 1
    assert started[0].returncode is not None, "the stuck docker rm was killed and collected"
    assert time.monotonic() - began < 10
