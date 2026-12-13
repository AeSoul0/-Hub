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

import secrets
import socket
import threading
import time
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any, Dict, Iterator, List, Optional

import uvicorn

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


@contextmanager
def mcp_server(pre_registered_redirect: Optional[str] = None) -> Iterator[SimpleNamespace]:
    """
    The server, until the block ends. With `pre_registered_redirect` the
    authorization server registers no client: one is registered beforehand,
    with a secret, for that return address.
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

    runner = uvicorn.Server(uvicorn.Config(server.streamable_http_app(), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=runner.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not runner.started:
        if time.monotonic() > deadline:
            raise RuntimeError("The test MCP server did not start.")
        time.sleep(0.05)

    try:
        yield SimpleNamespace(url=f"{base}/mcp", port=port, provider=provider)
    finally:
        runner.should_exit = True
        thread.join(timeout=10)


__all__ = ["PRE_REGISTERED_ID", "PRE_REGISTERED_SECRET", "Provider", "mcp_server"]
