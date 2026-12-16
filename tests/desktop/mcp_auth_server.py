"""
@file tests/desktop/mcp_auth_server.py
@description A real MCP server over Streamable HTTP with its own OAuth
authorization server (the MCP SDK's), on this computer, for the desktop
tests of "Connect" (ADR-097).

Like the one of tests/agent_engine/test_mcp_oauth.py, plus what the edges
need: tokens that can be revoked, a short-lived access token, a count of
renewals, and a mode without client registration, where the client is
registered beforehand (as Google's authorization server wants).
"""

from __future__ import annotations

import json
import secrets
import socket
import threading
import time
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any, Dict, Iterator, List, Optional

import uvicorn
from mcp.server.mcpserver import Context
from pydantic import BaseModel

PRE_REGISTERED_ID = "aehub-test.apps.googleusercontent.com"
PRE_REGISTERED_SECRET = "pre-registered-secret"  # nosec B105 - a test value


class Provider:
    """The SDK's OAuthAuthorizationServerProvider, in memory; it approves every sign-in."""

    def __init__(self) -> None:
        self.clients: Dict[str, Any] = {}
        self.codes: Dict[str, Any] = {}
        self.access: Dict[str, Any] = {}
        self.refresh: Dict[str, Any] = {}
        self.sign_ins = 0
        self.renewals = 0
        self.registrations = 0
        self.lifetime = 3600

    async def get_client(self, client_id: str) -> Any:
        return self.clients.get(client_id)

    async def register_client(self, client_info: Any) -> None:
        self.registrations += 1
        self.clients[client_info.client_id] = client_info

    async def authorize(self, client: Any, params: Any) -> str:
        from mcp.server.auth.provider import AuthorizationCode, construct_redirect_uri

        self.sign_ins += 1
        code = secrets.token_urlsafe(16)
        self.codes[code] = AuthorizationCode(
            code=code,
            scopes=params.scopes or [],
            expires_at=time.time() + 300,
            client_id=client.client_id,
            code_challenge=params.code_challenge,
            redirect_uri=params.redirect_uri,
            redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly,
            resource=params.resource,
        )
        return construct_redirect_uri(str(params.redirect_uri), code=code, state=params.state)

    async def load_authorization_code(self, client: Any, authorization_code: str) -> Any:
        return self.codes.get(authorization_code)

    def _issue(self, client_id: str, scopes: List[str], resource: Optional[str]) -> Any:
        from mcp.server.auth.provider import AccessToken, RefreshToken
        from mcp.shared.auth import OAuthToken

        access, refresh = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
        self.access[access] = AccessToken(
            token=access, client_id=client_id, scopes=scopes, expires_at=int(time.time()) + self.lifetime, resource=resource
        )
        self.refresh[refresh] = RefreshToken(token=refresh, client_id=client_id, scopes=scopes, resource=resource)
        return OAuthToken(
            access_token=access, token_type="Bearer", expires_in=self.lifetime, refresh_token=refresh, scope=" ".join(scopes) or None
        )

    async def exchange_authorization_code(self, client: Any, authorization_code: Any) -> Any:
        self.codes.pop(authorization_code.code, None)
        return self._issue(client.client_id, authorization_code.scopes, authorization_code.resource)

    async def load_refresh_token(self, client: Any, refresh_token: str) -> Any:
        return self.refresh.get(refresh_token)

    async def exchange_refresh_token(self, client: Any, refresh_token: Any, scopes: List[str]) -> Any:
        self.renewals += 1
        self.refresh.pop(refresh_token.token, None)
        return self._issue(client.client_id, scopes or refresh_token.scopes, refresh_token.resource)

    async def load_access_token(self, token: str) -> Any:
        return self.access.get(token)

    async def revoke_token(self, token: Any) -> None:
        self.access.pop(getattr(token, "token", ""), None)

    def expire_access(self) -> None:
        """Every access token stops working; the refresh tokens still do."""
        self.access.clear()

    def revoke_all(self) -> None:
        """The owner removed ÆHub from the service: nothing works any more."""
        self.access.clear()
        self.refresh.clear()


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class _Recorder:
    """
    ASGI around the server: the paths asked (to see the discovery), and with
    `wrong_issuer` an authorization server whose metadata names another
    issuer than the one it was fetched from (RFC 8414 section 3.3).
    """

    METADATA = "/.well-known/oauth-authorization-server"

    def __init__(self, app: Any, wrong_issuer: bool) -> None:
        self.app = app
        self.wrong_issuer = wrong_issuer
        self.paths: List[str] = []

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope.get("type") == "http":
            self.paths.append(scope["path"])
        if not (self.wrong_issuer and scope.get("type") == "http" and scope["path"].startswith(self.METADATA)):
            await self.app(scope, receive, send)
            return
        start: Dict[str, Any] = {}
        body: List[bytes] = []

        async def keep(message: Any) -> None:
            if message["type"] == "http.response.start":
                start.update(message)
                return
            body.append(message.get("body", b""))
            if message.get("more_body"):
                return
            data = json.loads(b"".join(body))
            data["issuer"] = "https://another-issuer.example/"
            raw = json.dumps(data).encode()
            headers = [(k, v) for k, v in start.get("headers", []) if k.lower() != b"content-length"]
            await send({**start, "headers": [*headers, (b"content-length", str(len(raw)).encode())]})
            await send({"type": "http.response.body", "body": raw})

        await self.app(scope, receive, keep)


@contextmanager
def mcp_server(pre_registered_redirect: Optional[str] = None, wrong_issuer: bool = False) -> Iterator[SimpleNamespace]:
    """
    The server, until the block ends. With `pre_registered_redirect` the
    authorization server registers no client: one is registered beforehand,
    with a secret, for that return address. With `wrong_issuer` its
    metadata names another issuer. `paths` are the addresses it was asked.
    """
    from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions
    from mcp.server.mcpserver import MCPServer
    from mcp.shared.auth import OAuthClientInformationFull

    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    provider = Provider()
    if pre_registered_redirect:
        provider.clients[PRE_REGISTERED_ID] = OAuthClientInformationFull(
            client_id=PRE_REGISTERED_ID,
            client_secret=PRE_REGISTERED_SECRET,
            redirect_uris=[pre_registered_redirect],
            token_endpoint_auth_method="client_secret_post",
            grant_types=["authorization_code", "refresh_token"],
            response_types=["code"],
        )
    server = MCPServer(
        "secure",
        auth_server_provider=provider,
        auth=AuthSettings(
            issuer_url=base,
            resource_server_url=f"{base}/mcp",
            validate_token_resource=False,
            client_registration_options=ClientRegistrationOptions(enabled=not pre_registered_redirect),
        ),
    )

    @server.tool()
    def list_pages() -> str:
        """The pages of the workspace."""
        return "signed in"

    recorder = _Recorder(server.streamable_http_app(), wrong_issuer)
    runner = uvicorn.Server(uvicorn.Config(recorder, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=runner.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not runner.started:
        if time.monotonic() > deadline:
            raise RuntimeError("The test MCP server did not start.")
        time.sleep(0.05)

    try:
        yield SimpleNamespace(url=f"{base}/mcp", port=port, provider=provider, paths=recorder.paths, recorder=recorder)
    finally:
        runner.should_exit = True
        thread.join(timeout=10)


class Count(BaseModel):
    pages: int


class Name(BaseModel):
    name: str


class _Watched:
    """
    ASGI around an MCP app: counts the JSON-RPC methods it receives and,
    for a server of before July 2026, answers `server/discover` with
    "method not found", as such a server does.
    """

    def __init__(self, app: Any, legacy: bool) -> None:
        self.app = app
        self.legacy = legacy
        self.methods: List[str] = []

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope.get("type") != "http" or scope.get("method") != "POST":
            await self.app(scope, receive, send)
            return
        chunks: List[bytes] = []
        more = True
        while more:
            message = await receive()
            chunks.append(message.get("body", b""))
            more = message.get("more_body", False)
        body = b"".join(chunks)
        try:
            request = json.loads(body or b"{}")
        except ValueError:
            request = {}
        method = request.get("method", "") if isinstance(request, dict) else ""
        self.methods.append(method)
        if self.legacy and method == "server/discover":
            answer = json.dumps(
                {"jsonrpc": "2.0", "id": request.get("id"), "error": {"code": -32601, "message": "Method not found"}}
            ).encode()
            await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
            await send({"type": "http.response.body", "body": answer})
            return
        sent = False

        async def replay() -> Any:
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}

        await self.app(scope, replay, send)


@contextmanager
def plain_server(legacy: bool = False) -> Iterator[SimpleNamespace]:
    """
    An MCP server without a sign-in, with a tool that returns structured
    content and one that asks the user for input. `legacy`: it does not
    know the July 2026 protocol and wants the initialize handshake.
    """
    from mcp.server.mcpserver import MCPServer

    server = MCPServer("plain")

    @server.tool()
    def count_pages() -> Count:
        """How many pages there are."""
        return Count(pages=3)

    @server.tool()
    async def ask_name(ctx: Context) -> str:
        """Asks the user for a name."""
        answer = await ctx.elicit("Your name?", Name)
        return str(answer)

    port = _free_port()
    watched = _Watched(server.streamable_http_app(), legacy)
    runner = uvicorn.Server(uvicorn.Config(watched, host="127.0.0.1", port=port, log_level="warning", lifespan="on"))
    thread = threading.Thread(target=runner.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not runner.started:
        if time.monotonic() > deadline:
            raise RuntimeError("The test MCP server did not start.")
        time.sleep(0.05)
    try:
        yield SimpleNamespace(url=f"http://127.0.0.1:{port}/mcp", port=port, methods=watched.methods)
    finally:
        runner.should_exit = True
        thread.join(timeout=10)


__all__ = ["PRE_REGISTERED_ID", "PRE_REGISTERED_SECRET", "Provider", "mcp_server", "plain_server"]
