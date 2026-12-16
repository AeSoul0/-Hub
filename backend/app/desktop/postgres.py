"""
@file backend/app/desktop/postgres.py
@description The Postgres + pgvector cluster of the desktop app (ADR-020).

The installer ships the server binaries; this module owns the cluster:
`initdb` on first start (scram-sha-256, random password from the OS keyring),
`pg_ctl start` on 127.0.0.1 and a free port, `pg_ctl stop` on exit. A
`postmaster.pid` left by a crash is removed when no server owns it.

One engine at a time owns the data folder: it holds `engine.lock` until it
exits, and the system lets the lock go even when the engine is killed. So a
server still running on the folder while the lock is free was left behind by
an engine that did not finish closing (killed by the shell after its
30 seconds, or crashed): the next engine stops it and starts its own.

The server listens only on loopback and has no Unix socket, so the password
is the only way in for other local accounts.
"""

from __future__ import annotations

import importlib
import os
import socket
import subprocess  # nosec B404 - runs the bundled Postgres binaries only
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import IO, List, Optional
from urllib.parse import quote

USER = "aehub"
DATABASE = "aehub"
START_TIMEOUT_SECONDS = 60
STOP_WAIT_SECONDS = 30
LOCK_FILE = "engine.lock"


class PostgresError(RuntimeError):
    pass


def free_port() -> int:
    """
    A port nobody listens on right now. Another process could take it before
    Postgres binds it; `start` then fails with a clear error.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


def hold_engine_lock(folder: Path) -> IO[bytes]:
    """
    Take the data folder for this engine, or say that ÆHub is already open.

    The returned file holds the lock: keep it open while the engine runs.
    The system lets the lock go when the file is closed or the process ends,
    however it ends.
    """
    folder.mkdir(parents=True, exist_ok=True)
    handle = open(folder / LOCK_FILE, "a+b")

    try:
        # os.name, not sys.platform: the type checker runs on Linux and would
        # take the Windows branch for unreachable. msvcrt is imported by name
        # for the same reason.
        if os.name == "nt":
            msvcrt = importlib.import_module("msvcrt")
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise PostgresError(
            "ÆHub is already open, or still closing: wait a moment and open it again."
        ) from None

    return handle


def plain_path(text: str) -> str:
    r"""
    A Windows path without its verbatim prefix: `\\?\C:\x` -> `C:\x`,
    `\\?\UNC\host\share` -> `\\host\share` (also with forward slashes).
    initdb finds `postgres` by its own path and cannot run a verbatim one
    ("no data was returned by command //?/C:/.../postgres.exe -V").
    """
    for prefix, unc in (("\\\\?\\", "\\\\"), ("//?/", "//")):
        if text.startswith(prefix):
            rest = text[len(prefix) :]
            return unc + rest[4:] if rest[:4].upper() in ("UNC\\", "UNC/") else rest
    return text


def find_bin_dir(explicit: Optional[str] = None) -> Path:
    """
    The folder holding initdb, pg_ctl and postgres: AEHUB_PG_BIN, the copy
    next to the installed app, or the first one on PATH.
    """
    suffix = ".exe" if sys.platform == "win32" else ""
    candidates: List[Path] = []

    for value in (explicit, os.getenv("AEHUB_PG_BIN")):
        if value:
            candidates.append(Path(plain_path(value)))

    candidates.append(Path(sys.prefix).parent / "postgres" / "bin")

    for entry in os.getenv("PATH", "").split(os.pathsep):
        if entry:
            candidates.append(Path(entry))

    for folder in candidates:
        if (folder / f"initdb{suffix}").is_file() and (folder / f"pg_ctl{suffix}").is_file():
            return folder

    raise PostgresError(
        "PostgreSQL binaries not found: set AEHUB_PG_BIN to the folder with initdb and pg_ctl."
    )


@dataclass
class EmbeddedPostgres:
    bin_dir: Path
    data_dir: Path
    password: str
    port: int = 0

    def _exe(self, name: str) -> str:
        suffix = ".exe" if sys.platform == "win32" else ""
        return str(self.bin_dir / f"{name}{suffix}")

    def _cwd(self) -> Optional[str]:
        """
        The folder the Postgres programs run in: the cluster's parent, never
        the app's own working folder. Run as an administrator, initdb and
        pg_ctl restart themselves with a restricted token, which may not be
        allowed into the folder the app was started from ("The current
        directory is invalid").
        """
        parent = self.data_dir.parent
        return str(parent) if parent.is_dir() else None

    def _run(
        self, args: List[str], timeout: int = START_TIMEOUT_SECONDS
    ) -> subprocess.CompletedProcess[str]:
        # The server must not inherit the console of the app: on Windows a
        # console window would open for every child.
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        return subprocess.run(  # nosec B603 - fixed binaries, no shell
            args,
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=flags,
            cwd=self._cwd(),
            check=False,
        )

    def _grant_current_user(self, folder: Path) -> None:
        """
        Run as an administrator, initdb and pg_ctl restart themselves with a
        restricted token that drops the Administrators group, and on Windows
        files an administrator creates can be owned by that group. An explicit
        grant to this account keeps the folder readable by the server.
        """
        # os.name, not sys.platform: the type checker runs on Linux and would
        # take the rest for unreachable.
        if os.name != "nt":
            return

        account = os.getenv("USERNAME", "")
        domain = os.getenv("USERDOMAIN", "")
        if not account:
            return

        self._run(
            [
                "icacls",
                str(folder),
                "/grant",
                f"{domain}\\{account}:(OI)(CI)F" if domain else f"{account}:(OI)(CI)F",
            ]
        )

    @property
    def log_file(self) -> Path:
        return self.data_dir.parent / "postgres.log"

    def initialized(self) -> bool:
        return (self.data_dir / "PG_VERSION").is_file()

    def init(self) -> None:
        """
        Create the cluster: superuser `aehub` with the password, loopback only.
        """
        self.data_dir.parent.mkdir(parents=True, exist_ok=True)
        self._grant_current_user(self.data_dir.parent)
        # initdb gets the folder ready, empty and with the grant above: given
        # one to create, it walks up the folders above it, and the restricted
        # token it runs with may not be allowed to look at them.
        self.data_dir.mkdir(exist_ok=True)
        descriptor, name = tempfile.mkstemp(prefix=".pgpass-init-", dir=self.data_dir.parent)
        password_file = Path(name)

        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as file:
                file.write(self.password)
            result = self._run(
                [
                    self._exe("initdb"),
                    "-D",
                    str(self.data_dir),
                    "-U",
                    USER,
                    "--auth=scram-sha-256",
                    f"--pwfile={password_file}",
                    "--encoding=UTF8",
                    "--no-locale",
                ]
            )
        finally:
            password_file.unlink(missing_ok=True)

        if result.returncode != 0:
            raise PostgresError(f"initdb failed: {result.stderr.strip() or result.stdout.strip()}")

        # No Unix socket and no network interface but loopback.
        with open(self.data_dir / "postgresql.conf", "a", encoding="utf-8") as conf:
            conf.write(
                "\n# ÆHub desktop (ADR-020)\n"
                "listen_addresses = '127.0.0.1'\n"
                "unix_socket_directories = ''\n"
            )

    def _pid_is_postgres(self) -> bool:
        """
        Whether the process postmaster.pid names is a Postgres server. After
        a crash and a restart of the computer, that number can belong to any
        other program: pg_ctl would call the server running, and a stop would
        signal that program. Unknown (not allowed to look): trust pg_ctl.
        """
        import psutil

        try:
            # Bytes, not text: the next line is the data folder in the
            # system's code page (Windows: "Æ" is 0xC6, not UTF-8), and a
            # decoding error would call a live server stale.
            pid = int((self.data_dir / "postmaster.pid").read_bytes().split()[0])
            name = psutil.Process(pid).name().lower()
        except (OSError, ValueError, IndexError, psutil.NoSuchProcess, psutil.ZombieProcess):
            return False
        except psutil.AccessDenied:
            return True
        return name.startswith("postgres")

    def running(self) -> bool:
        if (self.data_dir / "postmaster.pid").exists() and not self._pid_is_postgres():
            return False  # a file left by a crash, its number now someone else's
        result = self._run([self._exe("pg_ctl"), "status", "-D", str(self.data_dir)], timeout=15)
        return result.returncode == 0

    def _clear_stale_pid(self) -> None:
        pid_file = self.data_dir / "postmaster.pid"

        if pid_file.exists() and not self.running():
            pid_file.unlink()

    def start(self) -> None:
        if not self.initialized():
            self.init()

        self._clear_stale_pid()

        if self.running():
            raise PostgresError(
                f"Another Postgres server already uses {self.data_dir}: is ÆHub already open?"
            )

        if not self.port:
            self.port = free_port()

        # pg_ctl's output goes to a file, not a pipe: the server it spawns
        # inherits the handles, and a pipe would stay open until it exits.
        output_file = self.data_dir.parent / "pg_ctl.log"

        with open(output_file, "w", encoding="utf-8") as output:
            returncode = subprocess.run(  # nosec B603 - fixed binaries, no shell
                [
                    self._exe("pg_ctl"),
                    "start",
                    "-D",
                    str(self.data_dir),
                    "-l",
                    str(self.log_file),
                    "-w",
                    "-t",
                    str(START_TIMEOUT_SECONDS),
                    "-o",
                    f"-p {self.port}",
                ],
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                timeout=START_TIMEOUT_SECONDS + 10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                cwd=self._cwd(),
                check=False,
            ).returncode

        if returncode != 0:
            raise PostgresError(
                f"Postgres did not start (see {self.log_file}): "
                f"{output_file.read_text(encoding='utf-8', errors='replace').strip()}"
            )

        self._ensure_database()

    def _ensure_database(self) -> None:
        import psycopg2

        connection = psycopg2.connect(self.url(database="postgres"))

        try:
            connection.autocommit = True

            with connection.cursor() as cursor:
                cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (DATABASE,))

                if cursor.fetchone() is None:
                    cursor.execute(f'CREATE DATABASE "{DATABASE}"')
        finally:
            connection.close()

    def stop_leftover(self) -> bool:
        """
        Stop a server an earlier engine left running on the folder. Call it
        only while holding the engine lock: then no running ÆHub owns that
        server. Committed data is safe either way; "immediate" is used only
        if a fast stop does not work, and the server then recovers from its
        write-ahead log on the next start.
        """
        if not (self.initialized() and self.running()):
            return False

        for mode in ("fast", "immediate"):
            try:
                self._run(
                    [
                        self._exe("pg_ctl"),
                        "stop",
                        "-D",
                        str(self.data_dir),
                        "-m",
                        mode,
                        "-w",
                        "-t",
                        str(STOP_WAIT_SECONDS),
                    ],
                    timeout=STOP_WAIT_SECONDS + 10,
                )
            except subprocess.TimeoutExpired:
                pass

            if not self.running():
                return True

        raise PostgresError(
            f"A Postgres server left by an earlier ÆHub on {self.data_dir} does not stop: "
            "restart the computer, then open ÆHub again."
        )

    def stop(self) -> None:
        if self.initialized() and self.running():
            self._run(
                [self._exe("pg_ctl"), "stop", "-D", str(self.data_dir), "-m", "fast", "-w"],
                timeout=START_TIMEOUT_SECONDS,
            )

    def url(self, database: str = DATABASE) -> str:
        return (
            f"postgresql://{USER}:{quote(self.password, safe='')}@127.0.0.1:{self.port}/{database}"
        )


__all__ = ["EmbeddedPostgres", "PostgresError", "find_bin_dir", "free_port"]
