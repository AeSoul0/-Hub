"""
@file backend/app/skills/mcp_oauth.py
@description OAuth sign-in to MCP servers (ADR-086).

Some MCP servers want an OAuth sign-in instead of a fixed token. The MCP
SDK runs the protocol (discovery of the authorization server, dynamic
client registration, PKCE, refresh); this module gives it what ÆHub owns:

- **Where the tokens live**: one secret per server, `AEHUB_MCP_OAUTH_<id>`,
  in the OS keyring (desktop app) or the encrypted vault (Docker, ADR-059);
  without either, in this process only, until it ends. A value longer than
  Windows Credential Manager holds is written in parts. Never in a file or
  in the database in clear.
- **The sign-in**: the owner presses "Sign in" on the Tools page. The SDK
  is started with a redirect handler that hands the authorization address
  to the page, and a callback handler that waits for the browser to come
  back to /api/tools/mcp/oauth/callback with the code. The `state` the SDK
  generated ties the two; it is checked again by the SDK.
- **Every other connection is silent**: with tokens stored, the SDK renews
  them by itself; without, or when the renewal fails, no browser is ever
  opened from a run: the call fails with LoginNeeded, and the Tools page
  shows "Sign in".
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlsplit

if TYPE_CHECKING:
    from mcp.client.auth import OAuthClientProvider
    from mcp.shared.auth import AuthorizationCodeResult, OAuthClientInformationFull, OAuthClientMetadata, OAuthToken


logger = logging.getLogger(__name__)

CALLBACK_PATH = "/api/tools/mcp/oauth/callback"
SECRET_PREFIX = "AEHUB_MCP_OAUTH_"
# Waiting for the owner on the server's sign-in page.
FLOW_SECONDS = 600
# Waiting for the server to start the sign-in, and to finish it.
STEP_SECONDS = 30.0
# Windows Credential Manager keeps at most 2560 bytes, UTF-16: 1280 characters.
PART_CHARS = 1000
MAX_PARTS = 32


class LoginNeeded(Exception):
    """The server wants a sign-in, which only the owner can give."""

    def __init__(self, server_url: str) -> None:
        super().__init__(f"{server_url} wants a sign-in: Tools → MCP → Sign in.")


class OAuthFailed(Exception):
    """The sign-in did not complete."""


# ==============================================================================
# WHERE THE TOKENS LIVE
# ==============================================================================

_memory: Dict[str, str] = {}
_lock = threading.Lock()


def _normalized(server_url: str) -> str:
    return server_url.strip().rstrip("/").lower()


def secret_name(server_url: str) -> str:
    digest = hashlib.sha256(_normalized(server_url).encode("utf-8")).hexdigest()[:12].upper()
    return f"{SECRET_PREFIX}{digest}"


def _store() -> Any:
    from app.core.vault import key_store

    return key_store()


def storage_place() -> str:
    """Where tokens are kept: keyring, vault, or memory (lost at the next start)."""
    store = _store()
    if store is None:
        return "memory"
    return "vault" if getattr(store, "name", "") == "vault" else "keyring"


def _remove(store: Any, name: str) -> None:
    if hasattr(store, "delete"):
        store.delete(name)
    else:
        store.set(name, "")


def _read(name: str) -> Optional[str]:
    store = _store()
    if store is None:
        with _lock:
            return _memory.get(name)
    head = store.get(name)
    if not head:
        return None
    if not head.startswith("parts:"):
        return str(head)
    count = min(int(head.split(":", 1)[1] or 0), MAX_PARTS)
    return "".join(store.get(f"{name}_{index}") or "" for index in range(1, count + 1))


def _write(name: str, value: Optional[str]) -> None:
    store = _store()
    if store is None:
        with _lock:
            if value is None:
                _memory.pop(name, None)
            else:
                _memory[name] = value
        return

    head = store.get(name) or ""
    before = min(int(head.split(":", 1)[1] or 0), MAX_PARTS) if head.startswith("parts:") else 0

    if value is None:
        _remove(store, name)
        parts: List[str] = []
    else:
        parts = [value[start : start + PART_CHARS] for start in range(0, len(value), PART_CHARS)]
        if len(parts) > MAX_PARTS:
            raise OAuthFailed("The tokens of this server are too long to keep.")
        if len(parts) <= 1:
            store.set(name, value)
            parts = []
        else:
            for index, part in enumerate(parts, start=1):
                store.set(f"{name}_{index}", part)
            store.set(name, f"parts:{len(parts)}")

    for index in range(len(parts) + 1, before + 1):
        _remove(store, f"{name}_{index}")


def _document(server_url: str) -> Dict[str, Any]:
    try:
        raw = _read(secret_name(server_url))
        document = json.loads(raw) if raw else {}
    except Exception as exc:  # noqa: BLE001 - unreadable tokens mean signed out, logged without their content
        logger.warning("The MCP sign-in of %s cannot be read: %s", server_url, type(exc).__name__)
        return {}
    return document if isinstance(document, dict) else {}


def _save(server_url: str, document: Dict[str, Any]) -> None:
    _write(secret_name(server_url), json.dumps(document, separators=(",", ":"), sort_keys=True) if document else None)


def signed_in(server_url: str) -> bool:
    return bool(_document(server_url).get("tokens"))


def forget(server_url: str) -> None:
    """Sign out: the tokens and the client registration of this server go."""
    _forget_providers(server_url)
    _save(server_url, {})


class SecretTokenStorage:
    """The SDK's TokenStorage, over the secret of one server."""

    def __init__(self, server_url: str) -> None:
        self._server_url = server_url

    async def get_tokens(self) -> Optional[OAuthToken]:
        from mcp.shared.auth import OAuthToken

        tokens = _document(self._server_url).get("tokens")
        return OAuthToken.model_validate(tokens) if tokens else None

    async def set_tokens(self, tokens: OAuthToken) -> None:
        document = _document(self._server_url)
        document["tokens"] = tokens.model_dump(mode="json", exclude_none=True)
        _save(self._server_url, document)

    async def get_client_info(self) -> Optional[OAuthClientInformationFull]:
        from mcp.shared.auth import OAuthClientInformationFull

        client = _document(self._server_url).get("client")
        return OAuthClientInformationFull.model_validate(client) if client else None

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        document = _document(self._server_url)
        document["client"] = client_info.model_dump(mode="json", exclude_none=True)
        _save(self._server_url, document)


# ==============================================================================
# THE PROVIDER OF A CONNECTION
# ==============================================================================


def client_metadata(redirect_uri: str) -> OAuthClientMetadata:
    from mcp.shared.auth import OAuthClientMetadata

    # A public client: no secret to keep, PKCE protects the code.
    return OAuthClientMetadata.model_validate(
        {
            "client_name": "ÆHub",
            "redirect_uris": [redirect_uri],
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": "none",
        }
    )


# One silent provider per server (and event loop): the SDK renews the tokens
# under the provider's lock, so connections that share it cannot both spend
# the same refresh token. A provider per connection could, and with rotating
# refresh tokens the second renewal would sign the owner out.
_providers: Dict[Tuple[str, int], OAuthClientProvider] = {}


def _forget_providers(server_url: str) -> None:
    key = _normalized(server_url)
    for cached in [cached for cached in _providers if cached[0] == key]:
        _providers.pop(cached, None)


def provider(server_url: str) -> Optional[OAuthClientProvider]:
    """
    The silent provider of a signed-in server: it adds and renews the
    tokens, and never opens a sign-in page. None when not signed in.
    The same provider serves every connection to the server.
    """
    from mcp.client.auth import OAuthClientProvider

    document = _document(server_url)
    if not document.get("tokens"):
        _forget_providers(server_url)
        return None

    try:
        loop = id(asyncio.get_running_loop())
    except RuntimeError:
        loop = 0
    key = (_normalized(server_url), loop)
    cached = _providers.get(key)
    if cached is not None:
        return cached

    async def no_page(_url: str) -> None:
        raise LoginNeeded(server_url)

    async def no_answer() -> AuthorizationCodeResult:
        raise LoginNeeded(server_url)

    made = OAuthClientProvider(
        server_url=server_url,
        client_metadata=client_metadata(str(document.get("redirect_uri") or "http://localhost" + CALLBACK_PATH)),
        storage=SecretTokenStorage(server_url),
        redirect_handler=no_page,
        callback_handler=no_answer,
    )
    _providers[key] = made
    return made


def needs_login(exc: BaseException) -> bool:
    """Whether a connection failed for want of a sign-in (401, or LoginNeeded)."""
    seen: List[BaseException] = [exc]
    while seen:
        current = seen.pop()
        if isinstance(current, LoginNeeded):
            return True
        response = getattr(current, "response", None)
        if getattr(response, "status_code", None) == 401:
            return True
        if "401 Unauthorized" in str(current):
            return True
        seen.extend(getattr(current, "exceptions", ()) or ())
        for linked in (current.__cause__, current.__context__):
            if linked is not None and linked is not current:
                seen.append(linked)
        if len(seen) > 50:
            break
    return False


# ==============================================================================
# THE SIGN-IN
# ==============================================================================


@dataclass
class Flow:
    server_url: str
    return_to: str
    owner_id: str
    workspace_id: str
    created: float
    code: "asyncio.Future[AuthorizationCodeResult]"
    task: Optional["asyncio.Task[Any]"] = None
    finished: bool = field(default=False)


_flows: Dict[str, Flow] = {}


def _expire() -> None:
    now = time.monotonic()
    for state, flow in list(_flows.items()):
        if now - flow.created > FLOW_SECONDS:
            _flows.pop(state, None)
            if flow.task is not None and not flow.task.done():
                flow.task.cancel()


def flow_of(state: str) -> Optional[Flow]:
    _expire()
    return _flows.get(state)


def _describe(exc: BaseException) -> str:
    inner = getattr(exc, "exceptions", None)
    if inner:
        return _describe(inner[0])
    return f"{type(exc).__name__}: {exc}"[:300] if str(exc) else type(exc).__name__


async def start(server_url: str, redirect_uri: str, return_to: str, owner_id: str = "", workspace_id: str = "") -> Optional[str]:
    """
    Start a sign-in. Returns the address of the server's sign-in page, where
    the browser goes next; None when the server let ÆHub in without one.
    """
    from mcp.client.auth import OAuthClientProvider

    from .mcp_bridge import _list_remote_tools

    _expire()
    loop = asyncio.get_running_loop()
    page: "asyncio.Future[str]" = loop.create_future()
    code: "asyncio.Future[AuthorizationCodeResult]" = loop.create_future()
    flow = Flow(server_url, return_to, owner_id, workspace_id, time.monotonic(), code)

    # A client registered for another return address cannot use this one.
    document = _document(server_url)
    if document.get("redirect_uri") != redirect_uri:
        document.pop("client", None)
    document["redirect_uri"] = redirect_uri
    _save(server_url, document)

    async def show_page(url: str) -> None:
        state = (parse_qs(urlsplit(url).query).get("state") or [""])[0]
        if not state:
            raise OAuthFailed("The sign-in address has no state.")
        _flows[state] = flow
        if not page.done():
            page.set_result(url)

    async def wait_for_code() -> AuthorizationCodeResult:
        return await asyncio.wait_for(code, timeout=FLOW_SECONDS)

    interactive = OAuthClientProvider(
        server_url=server_url,
        client_metadata=client_metadata(redirect_uri),
        storage=SecretTokenStorage(server_url),
        redirect_handler=show_page,
        callback_handler=wait_for_code,
    )
    flow.task = asyncio.create_task(_list_remote_tools(server_url, auth=interactive))

    await asyncio.wait({page, flow.task}, timeout=STEP_SECONDS, return_when=asyncio.FIRST_COMPLETED)
    if page.done():
        return page.result()
    if flow.task.done():
        error = flow.task.exception()
        if error is not None:
            raise OAuthFailed(_describe(error))
        return None
    flow.task.cancel()
    raise OAuthFailed("The server did not start the sign-in in time.")


async def finish(state: str, code: str, issuer: Optional[str] = None) -> Flow:
    """The browser came back with a code: the SDK exchanges it for tokens."""
    from mcp.shared.auth import AuthorizationCodeResult

    flow = flow_of(state)
    if flow is None or flow.task is None:
        raise OAuthFailed("This sign-in has expired or was already used.")
    _flows.pop(state, None)
    flow.code.set_result(AuthorizationCodeResult(code=code, state=state, iss=issuer or None))
    try:
        await asyncio.wait_for(asyncio.shield(flow.task), timeout=STEP_SECONDS)
    except Exception as exc:  # noqa: BLE001 - the exchange failed: shown on the page, nothing kept
        raise OAuthFailed(_describe(exc)) from exc
    flow.finished = True
    # New tokens: the next connection starts from them, not from a provider
    # that read the old ones.
    _forget_providers(flow.server_url)
    return flow


def refuse(state: str) -> Optional[Flow]:
    """The owner refused on the server's page: the waiting sign-in ends."""
    flow = _flows.pop(state, None)
    if flow is not None and flow.task is not None and not flow.task.done():
        flow.task.cancel()
    return flow


__all__ = [
    "CALLBACK_PATH",
    "Flow",
    "LoginNeeded",
    "OAuthFailed",
    "SecretTokenStorage",
    "finish",
    "flow_of",
    "forget",
    "needs_login",
    "provider",
    "refuse",
    "secret_name",
    "signed_in",
    "start",
    "storage_place",
]
