"""
@file backend/app/workers/sandbox_service.py
@description The sandbox as a separate service, for ÆHub in Docker (Z5, ADR-062).

The backend container has no Docker and no Docker socket: it asks this
service, on a network only the two of them share, to run code. Only this
service holds the socket, and it builds the `docker run` command itself
(EphemeralSandboxManager: no network, nobody, read-only, limits), so a
request can choose only the code, the kind (python or shell) and a timeout
up to MAX_TIMEOUT: never the image, flags, mounts or limits.

- Every request carries AEHUB_SANDBOX_TOKEN (compared in constant time). An
  empty token refuses everything: the service fails closed.
- Bodies up to MAX_BODY, at most MAX_RUNNING runs at a time (then 429).
- Standard library only, plus pydantic for sandbox.py: a small image.

Run with `python -m app.workers.sandbox_service` (port 8090).
"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import os
import subprocess  # nosec B404 - a fixed `docker pull` of the configured image
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Tuple

from app.workers.sandbox import EphemeralSandboxManager

logger = logging.getLogger("aehub.sandbox_service")

PORT = 8090
MAX_BODY = 256 * 1024
MAX_TIMEOUT = 120
MAX_RUNNING = 4
KINDS = ("python", "shell")

_slots = threading.BoundedSemaphore(MAX_RUNNING)


def token() -> str:
    return (os.getenv("AEHUB_SANDBOX_TOKEN") or "").strip()


def authorized(header: str) -> bool:
    expected = token()
    if not expected or not header.startswith("Bearer "):
        return False
    return hmac.compare_digest(header[len("Bearer ") :].encode(), expected.encode())


def parse_run(body: bytes) -> Tuple[str, str, int]:
    """Kind, code and timeout of a run request; ValueError for anything else."""
    data = json.loads(body)
    if not isinstance(data, dict) or set(data) - {"kind", "code", "timeout"}:
        raise ValueError("Only kind, code and timeout.")
    kind, code, timeout = data.get("kind"), data.get("code"), data.get("timeout", 30)
    if kind not in KINDS or not isinstance(code, str) or not code:
        raise ValueError("kind is python or shell, code a non-empty string.")
    if not isinstance(timeout, int) or isinstance(timeout, bool) or not 1 <= timeout <= MAX_TIMEOUT:
        raise ValueError(f"timeout is 1 to {MAX_TIMEOUT} seconds.")
    return kind, code, timeout


def run(manager: EphemeralSandboxManager, kind: str, code: str, timeout: int) -> Dict[str, Any]:
    execute = manager.execute_python if kind == "python" else manager.execute_shell
    return asyncio.run(execute(code, timeout=timeout)).model_dump()


def make_handler(manager: EphemeralSandboxManager) -> type:
    class Handler(BaseHTTPRequestHandler):
        server_version = "aehub-sandbox"
        sys_version = ""

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - the base class's name
            logger.info("%s %s", self.address_string(), format % args)

        def _send(self, status: int, payload: Dict[str, Any]) -> None:
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/health":
                self._send(200, {"status": "ok"})
            else:
                self._send(404, {"detail": "Not found."})

        def do_POST(self) -> None:
            if self.path != "/run":
                self._send(404, {"detail": "Not found."})
                return
            if not authorized(self.headers.get("Authorization", "")):
                self._send(401, {"detail": "Missing or wrong sandbox token."})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = -1
            if not 0 < length <= MAX_BODY:
                self._send(413, {"detail": f"The body is 1 to {MAX_BODY} bytes."})
                return
            try:
                kind, code, timeout = parse_run(self.rfile.read(length))
            except (ValueError, UnicodeDecodeError) as exc:
                self._send(422, {"detail": str(exc)})
                return
            if not _slots.acquire(blocking=False):
                self._send(
                    429, {"detail": f"Already {MAX_RUNNING} runs at a time: try again shortly."}
                )
                return
            try:
                self._send(200, run(manager, kind, code, timeout))
            finally:
                _slots.release()

    return Handler


def pull_image(image: str) -> None:
    """Pull the sandbox image once at startup, so the first run is not spent downloading it."""
    try:
        subprocess.run(
            ["docker", "pull", "--quiet", image], check=False, timeout=600, capture_output=True
        )  # nosec B603 B607 - fixed command
    except Exception as exc:  # noqa: BLE001 - the first run will pull it
        logger.warning("Sandbox image not pulled at startup: %s", exc)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    if not token():
        logger.warning("AEHUB_SANDBOX_TOKEN is empty: every run is refused.")
    manager = EphemeralSandboxManager()
    # A crash of this service may have left containers running: the next
    # start removes them, so they never pile up.
    manager.remove_leftovers()
    threading.Thread(target=pull_image, args=(manager.image,), daemon=True).start()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), make_handler(manager))  # nosec B104 - only on the internal sandbox network
    logger.info("Sandbox service on port %d", PORT)
    server.serve_forever()


if __name__ == "__main__":
    main()
