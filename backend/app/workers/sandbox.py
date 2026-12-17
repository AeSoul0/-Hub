"""
@file backend/app/workers/sandbox.py
@description Secure ephemeral Docker-based execution sandbox.

Z5 (ADR-061), after the external audit:
- **Output limit while running**: stdout and stderr are read in chunks. Past
  MAX_OUTPUT_BYTES on either stream the container is stopped: what the code
  prints can no longer fill the backend's memory (the container's -m limit
  bounds the container, not what it prints).
- **Not root**: the code runs as `nobody` (65534), on top of cap-drop ALL,
  read-only root, no-new-privileges and no network.
- **Seccomp** (ADR-065): Docker's default profile, never `unconfined`. The
  CI checks inside a real sandbox that the filter is on and no capability
  is left; a profile of our own would have to follow every Docker release.
- **No orphan container**: every container has its own name and is removed
  with `docker rm -f` after a timeout, an output overflow or a stop. Killing
  the `docker run` client alone leaves the container running.
- **Separate service in Docker** (ADR-062): with AEHUB_SANDBOX_URL set (the
  Compose setup) the backend has no Docker and asks the sandbox service
  (`sandbox_service.py`), which alone holds the Docker socket and runs this
  same manager. Without it (desktop) Docker is called directly.
- **Desktop without Docker** (ADR-094): most PCs have no Docker. The code
  never runs outside a container instead: `sandbox_state()` says whether
  Docker is there (`not_installed`), installed but stopped (`not_running`)
  or `ready`; without the program the sandbox tools are not offered at all,
  and with Docker stopped a call answers at once with what to do, without
  starting anything. The Tools page shows the same state.
- **Python without Docker** (ADR-095): when Docker cannot run it and
  wasmtime is installed (the desktop app), Python runs in WebAssembly
  instead (`wasi_python.py`): the standard library, one scratch folder, no
  network, no host file, the same output cap and timeout. Shell commands stay
  Docker-only. Still never on the host's own interpreter.
"""

import asyncio
import logging
import os
import re
import secrets
import shutil
import subprocess  # nosec B404 - fixed docker commands only
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from pydantic import BaseModel

logger = logging.getLogger(__name__)

# Per stream: what is kept and returned. More stops the run.
MAX_OUTPUT_BYTES = 1024 * 1024
CHUNK = 64 * 1024
SANDBOX_USER = "65534:65534"
# Every sandbox container carries it, so a cleanup touches nothing else.
SANDBOX_LABEL = "aehub.sandbox=1"
TRUNCATED = "\n[Output stopped: it went over {limit} KB.]"
# How long `docker rm -f` may take, and how long a killed process has to exit.
REMOVE_TIMEOUT_SECONDS = 15.0
REAP_TIMEOUT_SECONDS = 5.0
# The container's only writable place: a tmpfs mounted inside the container,
# never a path of the host (CI-006: one line, so the nosec covers only it).
CONTAINER_TMPFS = "/tmp:size=50M,exec,mode=1777"  # nosec B108 - tmpfs inside the container, not the host's /tmp


# Whether Docker answers (ADR-094): how long the probe may take, and how long
# its answer is kept, so a run of calls does not ask Docker every time.
DOCKER_PROBE_TIMEOUT_SECONDS = 5.0
DOCKER_PROBE_TTL_SECONDS = 30.0

# service: the sandbox service runs the containers (Compose, ADR-062);
# ready: this computer's Docker answers; not_running: the program is there
# but its engine does not answer; not_installed: no Docker at all.
SERVICE, READY, NOT_RUNNING, NOT_INSTALLED = "service", "ready", "not_running", "not_installed"

UNAVAILABLE = {
    NOT_INSTALLED: (
        "Sandbox Error: Docker is not installed on this computer, so Python and shell are off. "
        "ÆHub never runs code outside the sandbox. Install Docker Desktop to turn them on."
    ),
    NOT_RUNNING: (
        "Sandbox Error: Docker is installed but not running. Start Docker Desktop and try again. "
        "ÆHub never runs code outside the sandbox."
    ),
}

NEVER_ON_HOST = "ÆHub never runs code outside the sandbox."
# The runner process: loading the runtime before the guest's own timeout starts.
WASI_GRACE_SECONDS = 15

_probe: Dict[str, Any] = {"at": None, "running": False}


def docker_cli() -> Optional[str]:
    """The docker program on the PATH, or None."""
    return shutil.which("docker")


def _probe_daemon() -> bool:
    """
    Whether Docker's engine answers: `docker version` names the server. The
    program is the one `docker_cli` found on the PATH: on Windows a bare
    "docker" would be looked up by the system elsewhere first (System32).
    """
    program = docker_cli()
    if program is None:
        return False
    try:
        answer = subprocess.run(  # nosec B603 - the docker found on the PATH, fixed arguments, no shell
            [program, "version", "--format", "{{.Server.Version}}"],
            capture_output=True,
            text=True,
            timeout=DOCKER_PROBE_TIMEOUT_SECONDS,
            check=False,
        )
    except Exception as exc:  # noqa: BLE001 - no answer is "not running"
        logger.debug("Docker did not answer: %s", type(exc).__name__)
        return False
    return answer.returncode == 0 and bool(answer.stdout.strip())


def sandbox_state(fresh: bool = False) -> str:
    """
    Where sandboxed code can run now (ADR-094). Blocking (it may start
    `docker version`): from async code, call it in a thread. The engine's
    answer is kept DOCKER_PROBE_TTL_SECONDS; `fresh` asks again.
    """
    if os.getenv("AEHUB_SANDBOX_URL", "").strip():
        return SERVICE
    if docker_cli() is None:
        return NOT_INSTALLED
    now = time.monotonic()
    checked = _probe["at"]
    if fresh or checked is None or now - checked > DOCKER_PROBE_TTL_SECONDS:
        _probe["running"] = _probe_daemon()
        _probe["at"] = now
    return READY if _probe["running"] else NOT_RUNNING


def forget_docker_probe() -> None:
    """Ask Docker again at the next call (after a sandbox call failed)."""
    _probe["at"] = None


def _wasi_enabled() -> bool:
    """
    Whether Python without Docker may run (ADR-095). Imported here, not at
    the top: the sandbox service's image (sandbox.dockerfile) holds only this
    file and sandbox_service.py, and never runs code outside Docker.
    """
    try:
        from app.workers import wasi_python
    except ImportError:
        return False
    return wasi_python.enabled()


class SandboxResult(BaseModel):
    """
    Result returned by a sandbox execution.
    """

    stdout: str
    stderr: str
    exit_code: int
    artifacts: Dict[str, str] = {}


class _Outcome(BaseModel):
    stdout: bytes = b""
    stderr: bytes = b""
    exit_code: int = 0
    timed_out: bool = False
    overflowed: bool = False


async def _reap(process: asyncio.subprocess.Process) -> None:
    """
    End a child process and collect it: killed if it still runs, then waited
    for. A process left running when its object goes away is an orphan, and
    Python warns about it later, wherever that happens to be (CI-003).
    """
    if process.returncode is None:
        try:
            process.kill()
        except ProcessLookupError:
            pass
    try:
        await asyncio.wait_for(process.wait(), timeout=REAP_TIMEOUT_SECONDS)
    except Exception as exc:  # noqa: BLE001 - cleanup: a process that will not die is logged, not raised
        logger.warning("Sandbox process %s did not exit after a kill: %s", process.pid, type(exc).__name__)


async def _read_capped(stream: Optional[asyncio.StreamReader], limit: int, overflow: asyncio.Event) -> bytes:
    """Read a stream to its end, keeping up to `limit` bytes; past it, flag the overflow."""
    if stream is None:
        return b""
    kept = bytearray()
    while True:
        chunk = await stream.read(CHUNK)
        if not chunk:
            return bytes(kept)
        room = limit - len(kept)
        kept += chunk[:room]
        if len(chunk) > room and not overflow.is_set():
            # The run is stopped; read on, discarding, until the pipe closes
            # so its transport ends with the process.
            overflow.set()


def _collect_drafts(scratch: Path) -> str:
    """
    The files the code left in /tmp/out (its scratch folder's "out"), kept as
    drafts of the conversation (ADR-112); a line for the model naming them.
    """
    from app.files import drafts

    session = drafts.current_session()
    if not session:
        return ""
    try:
        made = drafts.collect(session, scratch / drafts.SANDBOX_OUT)
    except OSError as exc:
        logger.warning("Sandbox files not kept: %s", exc)
        return ""
    if not made:
        return ""
    names = ", ".join(draft.name for draft in made)
    return f"\n[Drafts of this conversation, for the owner to preview and save: {names}]"


class EphemeralSandboxManager:
    """
    Manage isolated Python and shell execution through Docker.
    """

    def __init__(
        self,
        image: str = "python:3.11-slim",
        memory_limit: str = "512m",
        network_disabled: bool = True,
        max_output_bytes: int = MAX_OUTPUT_BYTES,
    ):
        self.image = image
        self.memory_limit = memory_limit
        self.network_disabled = network_disabled
        self.max_output_bytes = max_output_bytes

    def _docker_command(self, name: str, entry: List[str], env: Sequence[str] = ()) -> List[str]:
        cmd = [
            "docker",
            "run",
            "--rm",
            "-i",
            "--init",
            "--name",
            name,
            # The mark of every sandbox container: what remove_leftovers finds.
            "--label",
            SANDBOX_LABEL,
            "--user",
            SANDBOX_USER,
            "-m",
            self.memory_limit,
            "--memory-swap",
            self.memory_limit,
            "--cpus",
            "0.5",
            "--pids-limit",
            "50",
            "--read-only",
            "--security-opt",
            "no-new-privileges",
            "--security-opt",
            "apparmor=docker-default",
            "--cap-drop=ALL",
            "--tmpfs",
            CONTAINER_TMPFS,
        ]
        if self.network_disabled:
            cmd += ["--network", "none"]
        for variable in env:
            cmd += ["--env", variable]
        return cmd + [self.image] + entry

    @staticmethod
    def remove_leftovers() -> int:
        """
        Remove the sandbox containers a crash left behind: only those with
        SANDBOX_LABEL, never another container of the computer. Returns how
        many were removed; nothing when Docker does not answer.
        """
        try:
            listed = subprocess.run(  # nosec B603 B607 - fixed command, no shell
                ["docker", "ps", "-aq", "--filter", f"label={SANDBOX_LABEL}"],
                capture_output=True,
                text=True,
                timeout=REMOVE_TIMEOUT_SECONDS,
                check=False,
            )
        except Exception as exc:  # noqa: BLE001 - best effort: no docker
            logger.debug("Sandbox leftovers not listed: %s", exc)
            return 0
        ids = [line.strip() for line in listed.stdout.splitlines() if re.fullmatch(r"[0-9a-f]{12,64}", line.strip())]
        if listed.returncode != 0 or not ids:
            return 0
        try:
            subprocess.run(  # nosec B603 B607 - fixed command, ids checked above
                ["docker", "rm", "-f", *ids], capture_output=True, timeout=REMOVE_TIMEOUT_SECONDS * 4, check=False
            )
        except Exception as exc:  # noqa: BLE001 - best effort: a slow docker
            logger.warning("Sandbox leftovers not removed: %s", type(exc).__name__)
            return 0
        logger.warning("Removed %d sandbox container(s) left by an earlier crash.", len(ids))
        return len(ids)

    @staticmethod
    async def _remove_container(name: Optional[str]) -> None:
        """Remove the container itself: killing `docker run` does not stop it."""
        if not name:
            return
        try:
            process = await asyncio.create_subprocess_exec(
                "docker", "rm", "-f", name, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
            )
        except Exception as exc:  # noqa: BLE001 - best effort: no docker
            logger.debug("Sandbox container %s not removed: %s", name, exc)
            return
        try:
            await asyncio.wait_for(process.wait(), timeout=REMOVE_TIMEOUT_SECONDS)
        except Exception as exc:  # noqa: BLE001 - best effort: a slow or stuck docker
            logger.warning("Sandbox container %s not removed in time: %s", name, type(exc).__name__)
        finally:
            # A `docker rm` that does not answer is killed, never left behind.
            await _reap(process)

    async def _run_process(
        self, command: Sequence[str], timeout: float, container: Optional[str] = None, stdin: Optional[bytes] = None
    ) -> _Outcome:
        """
        Run a command with its output capped while it runs, and clean up its
        process (and container) whatever happens, cancellation included.
        """
        process: Optional[asyncio.subprocess.Process] = None
        overflow = asyncio.Event()
        readers: Tuple[asyncio.Task[bytes], ...] = ()
        done_reading: Optional[asyncio.Future[Any]] = None
        outcome = _Outcome()
        finished = False

        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            if stdin is not None and process.stdin is not None:
                # The code goes in whole, then the pipe closes: the child reads to its end.
                process.stdin.write(stdin)
                try:
                    await asyncio.wait_for(process.stdin.drain(), timeout=timeout)
                finally:
                    process.stdin.close()
            readers = (
                asyncio.create_task(_read_capped(process.stdout, self.max_output_bytes, overflow)),
                asyncio.create_task(_read_capped(process.stderr, self.max_output_bytes, overflow)),
            )
            done_reading = asyncio.gather(*readers)
            stop = asyncio.create_task(overflow.wait())
            try:
                waiting: List["asyncio.Future[Any]"] = [done_reading, stop]
                await asyncio.wait(waiting, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
            finally:
                stop.cancel()

            if overflow.is_set():
                outcome.overflowed = True
            elif not done_reading.done():
                outcome.timed_out = True
            else:
                await asyncio.wait_for(process.wait(), timeout=5)
                finished = True
        finally:
            if process is not None and process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
            if not finished:
                await self._remove_container(container)

            # The readers end once the pipes close (the process is gone).
            for reader in readers:
                try:
                    if not reader.done():
                        await asyncio.wait_for(reader, timeout=5)
                except BaseException:  # noqa: BLE001 - cleanup after a kill: cancellation included
                    reader.cancel()
            if done_reading is not None:
                if done_reading.done() and not done_reading.cancelled():
                    done_reading.exception()  # retrieved: no "never retrieved" warning
                else:
                    done_reading.cancel()

            if process is not None:
                await _reap(process)
                await asyncio.sleep(0)

        outcome.stdout = readers[0].result() if readers and readers[0].done() and not readers[0].cancelled() else b""
        outcome.stderr = readers[1].result() if readers and readers[1].done() and not readers[1].cancelled() else b""
        returncode = process.returncode if finished and process else None
        outcome.exit_code = 124 if outcome.timed_out else (returncode if returncode is not None else 1)
        return outcome

    def _result(self, outcome: _Outcome) -> SandboxResult:
        if outcome.timed_out:
            return SandboxResult(stdout="", stderr="Execution timed out.", exit_code=124)
        stdout = outcome.stdout.decode("utf-8", errors="replace")
        stderr = outcome.stderr.decode("utf-8", errors="replace")
        if outcome.overflowed:
            stderr += TRUNCATED.format(limit=self.max_output_bytes // 1024)
            return SandboxResult(stdout=stdout, stderr=stderr, exit_code=137)
        return SandboxResult(stdout=stdout, stderr=stderr, exit_code=outcome.exit_code)

    async def _remote(self, url: str, kind: str, code: str, timeout: int) -> SandboxResult:
        """Run through the sandbox service (ADR-062)."""
        import httpx

        headers = {"Authorization": f"Bearer {os.getenv('AEHUB_SANDBOX_TOKEN', '').strip()}"}
        try:
            async with httpx.AsyncClient(timeout=timeout + 30) as client:
                answer = await client.post(
                    url.rstrip("/") + "/run", json={"kind": kind, "code": code, "timeout": timeout}, headers=headers
                )
            if answer.status_code != 200:
                detail = answer.json().get("detail", answer.text[:200]) if answer.content else answer.reason_phrase
                return SandboxResult(
                    stdout="",
                    stderr=f"Sandbox Error: the sandbox service answered {answer.status_code}: {detail}",
                    exit_code=1,
                )
            return SandboxResult.model_validate(answer.json())
        except Exception as exc:  # noqa: BLE001 - a sandbox error becomes the command's result
            logger.warning("Sandbox service failed: %s", exc)
            return SandboxResult(
                stdout="",
                stderr=f"Sandbox Error: the sandbox service did not answer ({type(exc).__name__}).",
                exit_code=1,
            )

    async def _execute(self, entry: List[str], timeout: int, env: Sequence[str] = ()) -> SandboxResult:
        # Without Docker nothing is started, and nothing runs on the host
        # instead: the answer says what to do (ADR-094).
        state = await asyncio.to_thread(sandbox_state)
        if state in UNAVAILABLE:
            return SandboxResult(stdout="", stderr=UNAVAILABLE[state], exit_code=127)
        name = f"aehub-sandbox-{secrets.token_hex(6)}"
        try:
            outcome = await self._run_process(self._docker_command(name, entry, env), timeout, container=name)
            return self._result(outcome)
        except Exception as exc:  # noqa: BLE001 - a sandbox error becomes the command's result
            logger.warning("Sandbox command failed: %s", exc)
            forget_docker_probe()
            return SandboxResult(stdout="", stderr=f"Sandbox Error: {exc}", exit_code=1)

    async def execute_python(self, code: str, timeout: int = 30) -> SandboxResult:
        """
        Execute Python code inside an isolated Docker container.
        """
        service = os.getenv("AEHUB_SANDBOX_URL", "").strip()
        if service:
            return await self._remote(service, "python", code, timeout)
        state = await asyncio.to_thread(sandbox_state)
        if state in UNAVAILABLE and _wasi_enabled():
            return await self._execute_wasi(code, timeout)
        return await self._execute(["python", "-c", code], timeout, env=["PYTHONUNBUFFERED=1"])

    async def _execute_wasi(self, code: str, timeout: int) -> SandboxResult:
        """Python in WebAssembly, when Docker cannot run it (ADR-095)."""
        from app.workers import wasi_python

        try:
            root = await asyncio.to_thread(wasi_python.ensure_runtime)
        except RuntimeError as exc:
            logger.warning("Python without Docker unavailable: %s", exc)
            return SandboxResult(
                stdout="",
                stderr=f"Sandbox Error: {exc}. Try again when online, or install Docker Desktop. {NEVER_ON_HOST}",
                exit_code=127,
            )
        scratch = Path(await asyncio.to_thread(tempfile.mkdtemp, prefix="aehub-wasi-"))
        try:
            # /tmp/out for the files the owner should get (ADR-112).
            (scratch / "out").mkdir()
            command = wasi_python.runner_command(root, scratch, timeout)
            # The runner stops the guest at `timeout`; the process gets a few
            # seconds more for loading, then it is killed as a container is.
            outcome = await self._run_process(command, timeout + WASI_GRACE_SECONDS, stdin=code.encode("utf-8"))
            result = self._result(outcome)
            result.stdout += await asyncio.to_thread(_collect_drafts, scratch)
        except Exception as exc:  # noqa: BLE001 - a sandbox error becomes the command's result
            logger.warning("Python without Docker failed: %s", exc)
            return SandboxResult(stdout="", stderr=f"Sandbox Error: {type(exc).__name__}", exit_code=1)
        finally:
            await asyncio.to_thread(shutil.rmtree, scratch, True)
        if result.exit_code != 0 and "ModuleNotFoundError" in result.stderr:
            result.stderr += wasi_python.NO_PACKAGES
        return result

    async def execute_shell(self, command: str, timeout: int = 30) -> SandboxResult:
        """
        Execute a shell command inside an isolated Docker container.
        """
        service = os.getenv("AEHUB_SANDBOX_URL", "").strip()
        if service:
            return await self._remote(service, "shell", command, timeout)
        return await self._execute(["sh", "-c", command], timeout)


sandbox_manager = EphemeralSandboxManager()
