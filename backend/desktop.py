"""
@file backend/desktop.py
@description The desktop app's sidecar (roadmap M14, ADR-020).

The Tauri shell starts this process with a pipe on stdin and stdout:

1. secrets from the OS keyring (login key and database password are
   created on first start, provider keys come from the Settings page);
2. the bundled Postgres + pgvector cluster, on 127.0.0.1 and a free port;
3. the API with the exported frontend, on 127.0.0.1 and another free port,
   with in-process events and cache instead of Redis;
4. one JSON line on stdout: {"event": "ready", "url": ".../desktop/launch/<token>"}.
   The window opens that URL; the token is good once.

When stdin closes (the window was closed, or the shell died) the API stops
and so does Postgres. A second engine on the same data folder is refused,
and a Postgres server an earlier engine left running is stopped first. Errors before "ready" are one JSON line too:
{"event": "error", "message": ...}, and the exit code is 1.

    python desktop.py [--data-dir DIR] [--pg-bin DIR] [--frontend-dir DIR]
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import io
import json
import os
import secrets as token_source
import sys
import threading
from collections.abc import Callable, Iterable
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Dict, List, Optional

if TYPE_CHECKING:
    from app.desktop.launch import SecretStore


BACKEND_DIR = Path(__file__).resolve().parent
DB_PASSWORD_KEY = "AEHUB_DESKTOP_DB_PASSWORD"


def emit(event: str, **fields: object) -> None:
    """
    One JSON line for the shell; everything else goes to stderr.
    """
    out = sys.__stdout__
    if out is None:
        return
    out.write(json.dumps({"event": event, **fields}) + "\n")
    out.flush()


def default_data_dir() -> Path:
    if os.getenv("AEHUB_DATA_DIR"):
        return Path(os.environ["AEHUB_DATA_DIR"])

    if sys.platform == "win32" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "AEHub"

    data_home = Path(os.getenv("XDG_DATA_HOME", ""))
    if not data_home.is_absolute():
        data_home = Path.home() / ".local" / "share"
    return data_home / "aehub-desktop"


def default_workspace() -> Path:
    documents = Path.home() / "Documents"

    return (documents if documents.is_dir() else Path.home()) / "AEHub"


def load_launcher() -> ModuleType:
    """
    The keyring code of `scripts/aehub.py`, shared with the Docker launcher:
    next to this file in the installed app, under scripts/ in the repo.
    """
    candidates = [
        os.getenv("AEHUB_LAUNCHER", ""),
        str(BACKEND_DIR / "aehub_launcher.py"),
        str(BACKEND_DIR.parent / "scripts" / "aehub.py"),
    ]

    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            spec = importlib.util.spec_from_file_location("aehub_launcher", candidate)
            if spec is None or spec.loader is None:
                continue
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module

    raise RuntimeError("The ÆHub launcher (aehub.py) is missing from this installation.")


def port_is_free(port: int) -> bool:
    """Whether nothing listens on this loopback port now."""
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def secret(store: SecretStore, key: str) -> str:
    """
    The value of a generated secret, created on first start.
    """
    value = store.get(key)

    if not value:
        value = token_source.token_urlsafe(32)
        store.set(key, value)

    return value


def desktop_environment(
    store: SecretStore,
    secret_names: Iterable[str],
    postgres_url: str,
    api_port: int,
    frontend_dir: Optional[Path],
    base: Optional[Dict[str, str]] = None,
    data_dir: Optional[Path] = None,
) -> Dict[str, str]:
    """
    The API's environment. The user's own environment wins for the folder
    and the embedder; the database, events and origin are always ours.
    """
    env = dict(os.environ if base is None else base)

    for key in secret_names:
        value = store.get(key)
        if value:
            env[key] = value

    env.setdefault("AEHUB_ALLOWED_DIRS", str(default_workspace()))
    # The same embedder as the Docker setup (ADR-095, closing ADR-020 point 9):
    # MiniLM on ONNX Runtime, downloaded once. Until it is here, memory is
    # found by full text, and the vectors catch up in the background.
    env.setdefault("AEHUB_EMBEDDER", "sentence-transformers")

    if data_dir is not None:
        # The SISTEMA page reads the embedded cluster's pid from here (F9).
        env.setdefault("AEHUB_DATA_DIR", str(data_dir))
        # Speech models are downloaded once, next to the database.
        env.setdefault("AEHUB_VOICE_MODELS_DIR", str(data_dir / "voice"))
        # The embedding model too (ADR-095), not in a cache the owner may clear.
        env.setdefault("HF_HOME", str(data_dir / "models"))
        env.setdefault("AEHUB_SKILL_INDEX_PATH", str(data_dir / "skill_index.sqlite3"))
        # The engine's events next to the database too: by default the file
        # is relative to the working folder, which for the app is wherever it
        # was started from (the home folder, the install folder, or one the
        # owner cannot write to, and then every run failed).
        env.setdefault("AEHUB_FLIGHT_RECORDER_PATH", str(data_dir / "flight_recorder.jsonl"))

        # Home devices: home.json next to the database, outside the
        # agent's working folder.
        if (data_dir / "home.json").is_file():
            env.setdefault("AEHUB_HOME_DEVICES", str(data_dir / "home.json"))

    origin = f"http://127.0.0.1:{api_port}"
    env.update(
        {
            "POSTGRES_URL": postgres_url,
            "REDIS_URL": "memory://",
            "AEHUB_EVENT_BUS": "memory",
            "FRONTEND_URL": origin,
            "AEHUB_HOST": "127.0.0.1",
            "ENVIRONMENT": "desktop",
        }
    )

    if frontend_dir is not None:
        env["AEHUB_FRONTEND_DIR"] = str(frontend_dir)

    return env


def watch_stdin(on_close: Callable[[], None]) -> threading.Thread:
    """
    Call on_close when the shell closes our stdin (or dies).
    """

    def read_until_eof() -> None:
        try:
            while sys.stdin.readline():
                pass
        finally:
            on_close()

    thread = threading.Thread(target=read_until_eof, name="aehub-stdin", daemon=True)
    thread.start()
    return thread


def serve(
    api_port: int, token_url: str, frontend_ready: bool, data_dir: Optional[Path] = None
) -> None:
    import uvicorn

    sys.path.insert(0, str(BACKEND_DIR))
    from main import app

    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=api_port,
        log_level="warning",
        access_log=False,
        lifespan="on",
        # A browser can keep an event stream open as the desktop window closes.
        timeout_graceful_shutdown=10,
    )
    server = uvicorn.Server(config)

    def stop() -> None:
        server.should_exit = True

    async def announce() -> None:
        while not server.started:
            if server.should_exit:
                return
            await asyncio.sleep(0.05)
        if data_dir is not None:
            # Where editors find this engine (ACP, ADR-098): the port changes at every start.
            from app.acp.credentials import write_discovery

            write_discovery(data_dir, api_port)
        emit("ready", url=token_url, port=api_port, frontend=frontend_ready)

    async def main() -> None:
        watch_stdin(stop)
        announcer = asyncio.create_task(announce())
        try:
            await server.serve()
        finally:
            announcer.cancel()
            if data_dir is not None:
                from app.acp.credentials import remove_discovery

                remove_discovery(data_dir)

    asyncio.run(main())


def run(args: argparse.Namespace) -> int:
    # The log (stderr, a file the shell opened) is UTF-8 everywhere: on
    # Windows Python would write it in the ANSI code page, and "ÆHub" would
    # not read back (found by the desktop experience suite).
    if isinstance(sys.stderr, io.TextIOWrapper):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    # stdout is the shell's channel: prints of the app go to stderr.
    sys.stdout = sys.stderr

    data_dir = Path(args.data_dir) if args.data_dir else default_data_dir()
    data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    launcher = load_launcher()
    store = launcher.open_store()
    launcher.ensure_login_key(store)

    sys.path.insert(0, str(BACKEND_DIR))
    from app.desktop.postgres import EmbeddedPostgres, find_bin_dir, free_port, hold_engine_lock

    fixed_port = int(os.getenv("AEHUB_DESKTOP_PORT") or "0")
    if not 0 <= fixed_port <= 65535:
        raise ValueError("AEHUB_DESKTOP_PORT must be between 0 and 65535.")
    if fixed_port and not port_is_free(fixed_port):
        # Otherwise uvicorn would stop with no word to the window.
        raise RuntimeError(
            f"Port {fixed_port} (AEHUB_DESKTOP_PORT) is already in use on this computer: "
            "close what uses it, or choose another port."
        )
    # Held until this process ends: the system lets it go even if the shell
    # kills us, so the next engine knows any server left here is an orphan.
    engine_lock = hold_engine_lock(data_dir)
    postgres = EmbeddedPostgres(
        bin_dir=find_bin_dir(args.pg_bin),
        data_dir=data_dir / "pgdata",
        password=secret(store, DB_PASSWORD_KEY),
    )
    if postgres.stop_leftover():
        print(
            f"Stopped a Postgres server an earlier ÆHub left on {postgres.data_dir}.",
            file=sys.stderr,
        )
    postgres.start()

    try:
        api_port = fixed_port or free_port()
        frontend_dir = (
            Path(args.frontend_dir)
            if args.frontend_dir
            else BACKEND_DIR.parent / "frontend" / "out"
        )
        frontend_ready = (frontend_dir / "index.html").is_file()

        os.environ.update(
            desktop_environment(
                store,
                launcher.SECRETS,
                postgres.url(),
                api_port,
                frontend_dir if frontend_ready else None,
                data_dir=data_dir,
            )
        )
        Path(os.environ["AEHUB_ALLOWED_DIRS"].split(os.pathsep)[0]).mkdir(
            parents=True, exist_ok=True
        )

        from app.desktop.launch import enable, issue_launch_token

        enable(store)
        token = issue_launch_token()
        serve(
            api_port,
            f"http://127.0.0.1:{api_port}/desktop/launch/{token}",
            frontend_ready,
            data_dir,
        )
    finally:
        postgres.stop()
        engine_lock.close()

    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="ÆHub desktop sidecar")
    parser.add_argument("--data-dir", help="cluster and logs (default: per-user app data)")
    parser.add_argument("--pg-bin", help="folder with initdb and pg_ctl")
    parser.add_argument("--frontend-dir", help="exported frontend (default: ../frontend/out)")
    parser.add_argument(
        "--python-packages", help="directory of dependencies installed with the Linux app"
    )
    args = parser.parse_args(argv)

    if args.python_packages:
        sys.path.insert(0, str(Path(args.python_packages).resolve()))

    try:
        return run(args)
    except Exception as error:  # noqa: BLE001 - reported to the desktop shell, which shows it
        emit("error", message=str(error))
        return 1


if __name__ == "__main__":
    sys.exit(main())
