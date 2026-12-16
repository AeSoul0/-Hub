"""
@file backend/app/acp/agent.py
@description The ACP methods of Aurora (ADR-098, protocol version 1).

| Method | What Aurora does |
|---|---|
| `initialize` | version 1; text, images and embedded files in prompts; `session/close` |
| `authenticate` | reads the device key again (saved by `acp.py --login`) and signs in |
| `session/new` | a new ÆHub conversation, `acp-<id>`, shown in the Nucleo's history too |
| `session/prompt` | a command of that conversation, through the Nucleo's endpoint |
| `session/cancel` | stops the turn's runs; a parked one has its approval denied |
| `session/close` | the same, then the session is forgotten by the bridge |

Not offered: `session/load` and `session/resume` (the conversation stays in
ÆHub), modes and config options. The editor's `mcpServers` are not started:
in ÆHub an MCP server is connected from TOOLS → Connections, with its
allowlist, sandbox and risk floor (ADR-088, ADR-091, ADR-097), and a server
an editor names in a request would bypass all three.
"""

from __future__ import annotations

import asyncio
import base64
import logging
import re
import uuid
from collections.abc import Callable
from pathlib import PurePosixPath
from typing import Any

from app.acp import PROTOCOL_VERSION
from app.acp.backend import Aehub, BackendError, Unauthorized
from app.acp.credentials import is_device_key
from app.acp.jsonrpc import (
    AUTH_REQUIRED,
    INVALID_PARAMS,
    INVALID_REQUEST,
    METHOD_NOT_FOUND,
    Connection,
    RpcError,
)
from app.acp.turns import Turn

logger = logging.getLogger(__name__)

AUTH_METHOD = "aehub-device"
STREAM_WAIT_SECONDS = 10.0
_IMAGE_SUFFIX = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
# What ÆHub reads as text in an attachment; other names get ".txt".
_TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".log"}
_WINDOWS_ABSOLUTE = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\[^\\/]+[\\/])")

MCP_NOTE = {
    "it": (
        "Nota: i server MCP indicati dall'editor non sono stati avviati. In ÆHub i servizi MCP si "
        "collegano da STRUMENTI → Collegamenti, con le verifiche di sicurezza."
    ),
    "en": (
        "Note: the MCP servers named by the editor were not started. In ÆHub MCP services are "
        "connected from TOOLS → Connections, with their security checks."
    ),
}


def is_absolute(path: Any) -> bool:
    """An absolute path on POSIX or Windows (drive or UNC), as ACP requires for cwd."""
    return isinstance(path, str) and (
        path.startswith("/") or _WINDOWS_ABSOLUTE.match(path) is not None
    )


def _attachment_name(uri: str, fallback: str) -> str:
    name = PurePosixPath(uri.replace("\\", "/").split("?")[0]).name or fallback
    name = "".join(ch for ch in name if ch.isprintable())[:120] or fallback
    return name if PurePosixPath(name).suffix.lower() in _TEXT_SUFFIXES else f"{name}.txt"


def prompt_parts(blocks: Any) -> tuple[str, list[tuple[str, bytes, str]]]:
    """The text of a prompt and its files, as the command endpoint takes them."""
    if not isinstance(blocks, list) or not blocks:
        raise RpcError(INVALID_PARAMS, "The prompt is empty.")
    texts: list[str] = []
    files: list[tuple[str, bytes, str]] = []
    for block in blocks:
        if not isinstance(block, dict):
            raise RpcError(INVALID_PARAMS, "A prompt block is not an object.")
        kind = block.get("type")
        if kind == "text" and isinstance(block.get("text"), str):
            texts.append(block["text"])
        elif kind == "resource_link" and isinstance(block.get("uri"), str):
            texts.append(f"[{block.get('name') or 'file'}: {block['uri']}]")
        elif kind == "image":
            suffix = _IMAGE_SUFFIX.get(str(block.get("mimeType")))
            data = _decode(block.get("data"))
            if suffix and data is not None:
                files.append((f"image-{len(files) + 1}{suffix}", data, str(block["mimeType"])))
        elif kind == "resource" and isinstance(block.get("resource"), dict):
            resource = block["resource"]
            uri = str(resource.get("uri") or "")
            if isinstance(resource.get("text"), str):
                files.append(
                    (
                        _attachment_name(uri, f"file-{len(files) + 1}"),
                        resource["text"].encode("utf-8"),
                        "text/plain",
                    )
                )
            else:
                texts.append(f"[file: {uri}]")
    text = "\n".join(part for part in texts if part.strip()).strip()
    if not text and not files:
        raise RpcError(INVALID_PARAMS, "The prompt has no text.")
    return text or "(see the attachments)", files


def _decode(data: Any) -> bytes | None:
    if not isinstance(data, str):
        return None
    try:
        return base64.b64decode(data, validate=True)
    except ValueError:
        return None


class Session:
    def __init__(self, session_id: str, cwd: str, mcp_named: bool) -> None:
        self.id = session_id
        self.cwd = cwd
        self.mcp_note = mcp_named
        self.turn: Turn | None = None


class AcpAgent:
    """One editor connection: its sessions, the backend and the live events."""

    def __init__(
        self,
        url: str,
        load_key: Callable[[], str | None],
        version: str,
        language: str = "it",
        backend_factory: Callable[[str, str], Aehub] = Aehub,
    ) -> None:
        self.url = url
        self.version = version
        self.language = language if language in MCP_NOTE else "it"
        self._load_key = load_key
        self._backend_factory = backend_factory
        self.backend: Aehub | None = None
        self.connection: Connection | None = None
        self.sessions: dict[str, Session] = {}
        self._client_terminal = False
        self._stream: asyncio.Task[None] | None = None
        self._stream_open = asyncio.Event()
        self._boot: str | None = None

    # ------------------------------------------------------------ plumbing

    async def handle_request(self, method: str, params: Any) -> Any:
        params = params if isinstance(params, dict) else {}
        handlers = {
            "initialize": self.initialize,
            "authenticate": self.authenticate,
            "session/new": self.new_session,
            "session/prompt": self.prompt,
            "session/close": self.close_session,
        }
        handler = handlers.get(method)
        if handler is None:
            raise RpcError(METHOD_NOT_FOUND, f"Method not found: {method}")
        return await handler(params)

    async def handle_notification(self, method: str, params: Any) -> None:
        if method == "session/cancel" and isinstance(params, dict):
            session = self.sessions.get(str(params.get("sessionId")))
            if session is not None and session.turn is not None:
                await session.turn.cancel()

    async def shutdown(self) -> None:
        for session in self.sessions.values():
            if session.turn is not None:
                await session.turn.cancel()
        if self._stream is not None:
            self._stream.cancel()
        if self.backend is not None:
            await self.backend.close()

    # -------------------------------------------------------------- methods

    def _auth_methods(self) -> list[dict[str, Any]]:
        method: dict[str, Any] = {
            "id": AUTH_METHOD,
            "name": "ÆHub",
            "description": "Collega questo editor ad ÆHub con una chiave dispositivo (acp.py --login).",
        }
        if self._client_terminal:
            method.update({"type": "terminal", "args": ["--login"]})
        return [method]

    async def initialize(self, params: dict[str, Any]) -> dict[str, Any]:
        capabilities = params.get("clientCapabilities")
        auth = capabilities.get("auth") if isinstance(capabilities, dict) else None
        self._client_terminal = isinstance(auth, dict) and auth.get("terminal") is True
        return {
            # Version 1 is the only one: an editor asking for another gets 1 and decides.
            "protocolVersion": PROTOCOL_VERSION,
            "agentCapabilities": {
                "loadSession": False,
                "promptCapabilities": {"image": True, "audio": False, "embeddedContext": True},
                "mcpCapabilities": {"http": False, "sse": False},
                "sessionCapabilities": {"close": {}},
            },
            "agentInfo": {
                "name": "aehub-aurora",
                "title": "Aurora (ÆHub)",
                "version": self.version,
            },
            "authMethods": self._auth_methods(),
        }

    async def _signed_in(self) -> Aehub:
        if self.backend is not None:
            return self.backend
        key = self._load_key()
        if not is_device_key(key):
            raise RpcError(AUTH_REQUIRED, "Authentication required: run acp.py --login.")
        backend = self._backend_factory(self.url, str(key))
        try:
            await backend.sign_in()
        except Unauthorized as error:
            await backend.close()
            raise RpcError(AUTH_REQUIRED, str(error)) from error
        except BackendError as error:
            await backend.close()
            raise RpcError(INVALID_REQUEST, str(error)) from error
        self.backend = backend
        return backend

    async def authenticate(self, params: dict[str, Any]) -> dict[str, Any]:
        if params.get("methodId") != AUTH_METHOD:
            raise RpcError(INVALID_PARAMS, "Unknown authentication method.")
        await self._signed_in()
        return {}

    async def new_session(self, params: dict[str, Any]) -> dict[str, Any]:
        cwd = params.get("cwd")
        if not is_absolute(cwd):
            raise RpcError(INVALID_PARAMS, "cwd must be an absolute path.")
        servers = params.get("mcpServers")
        if servers is not None and not isinstance(servers, list):
            raise RpcError(INVALID_PARAMS, "mcpServers must be a list.")
        await self._signed_in()
        await self._ensure_stream()
        session_id = f"acp-{uuid.uuid4().hex[:24]}"
        self.sessions[session_id] = Session(session_id, str(cwd), bool(servers))
        return {"sessionId": session_id}

    async def prompt(self, params: dict[str, Any]) -> dict[str, Any]:
        session = self.sessions.get(str(params.get("sessionId")))
        if session is None:
            raise RpcError(INVALID_PARAMS, "Unknown session.")
        if session.turn is not None:
            raise RpcError(INVALID_REQUEST, "A prompt of this session is still running.")
        text, files = prompt_parts(params.get("prompt"))
        backend = await self._signed_in()
        await self._ensure_stream()
        turn = Turn(session.id, backend, self._notify, self._ask_permission, self.language)
        session.turn = turn
        try:
            if session.mcp_note:
                session.mcp_note = False
                await turn.say(MCP_NOTE[self.language])
            stop = await turn.run(text, files)
        finally:
            session.turn = None
        return {"stopReason": stop}

    async def close_session(self, params: dict[str, Any]) -> dict[str, Any]:
        session = self.sessions.pop(str(params.get("sessionId")), None)
        if session is None:
            raise RpcError(INVALID_PARAMS, "Unknown session.")
        if session.turn is not None:
            await session.turn.cancel()
        return {}

    # ------------------------------------------------------- editor calls

    async def _notify(self, params: dict[str, Any]) -> None:
        if self.connection is not None:
            await self.connection.notify("session/update", params)

    async def _ask_permission(self, params: dict[str, Any]) -> Any:
        if self.connection is None:
            return None
        return await self.connection.request("session/request_permission", params)

    # --------------------------------------------------------- live events

    async def _ensure_stream(self) -> None:
        if self._stream is None or self._stream.done():
            self._stream_open.clear()
            self._stream = asyncio.ensure_future(self._pump())
        try:
            await asyncio.wait_for(self._stream_open.wait(), STREAM_WAIT_SECONDS)
        except asyncio.TimeoutError as error:
            raise RpcError(
                INVALID_REQUEST, f"ÆHub is not sending its live events ({self.url})."
            ) from error

    async def _pump(self) -> None:
        """The workspace's events to the turns, reconnecting while the bridge lives."""
        delay = 1.0
        while self.backend is not None:
            try:
                async for event in self.backend.events():
                    delay = 1.0
                    await self._dispatch(event)
            except asyncio.CancelledError:
                raise
            except Unauthorized as error:
                logger.warning("Event stream refused: %s", error)
                try:
                    await self.backend.sign_in()
                except BackendError as again:
                    logger.warning("Sign-in failed: %s", again)
            except BackendError as error:
                logger.warning("Event stream lost: %s", error)
            self._stream_open.clear()
            await asyncio.sleep(delay)
            delay = min(delay * 2, 10.0)

    async def _dispatch(self, event: dict[str, Any]) -> None:
        kind, data = event["type"], event["data"]
        if kind == "stream.open":
            boot = data.get("boot")
            if self._boot is not None and boot != self._boot:
                for session in self.sessions.values():
                    if session.turn is not None:
                        await session.turn.on_restart()
            self._boot = boot if isinstance(boot, str) else None
            self._stream_open.set()
            return
        for session in list(self.sessions.values()):
            if session.turn is not None:
                try:
                    await session.turn.on_event(kind, data)
                except BackendError as error:
                    logger.warning("Event %s not handled: %s", kind, error)


__all__ = ["AUTH_METHOD", "AcpAgent", "is_absolute", "prompt_parts"]
