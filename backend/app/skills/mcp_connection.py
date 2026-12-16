"""
@file backend/app/skills/mcp_connection.py
@description One connection to one MCP server (ADR-033): the capped,
pinned HTTP transport, the client with the server's login, and the
discovery of its tools within a budget. Split from `mcp_bridge.py`
alongside `mcp_servers.py` (the allowlist and the server's identity).

- **Calls**: each call opens its own connection and closes it, so there
  is no long-lived session to leak between runs.
- **Limits** (MCP-001, MCP-003): every HTTP answer of a server is cut off
  past MAX_RESPONSE_BYTES while it is read, so a server cannot fill the
  backend's memory before the output limit applies.
- **Discovery** (MCP-007): the whole listing of one server has a budget
  too: MAX_DISCOVERY_BYTES over all its pages, MAX_TOOLS_PER_SERVER
  tools, MAX_DISCOVERY_PAGES pages and LIST_TIMEOUT_SECONDS. Past any of
  them the server keeps no tool: a partial list is never shown as complete.
- **Pinned connections**: every connection that leaves this computer goes
  through the pinned proxy (`core/pinned_proxy.py`, as the browser's): the
  host is resolved once, every address is checked, and the connection goes
  to that checked address with the name kept for TLS. A second DNS answer
  cannot move it to a private address, the server's own host included.
  Redirects are not followed. A request to this computer, for a server on
  this computer, goes straight.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, TypeVar
from urllib.parse import urlsplit

from .mcp_servers import _is_loopback, _normalize_server_url, token_for, transport_problem

if TYPE_CHECKING:
    import httpx2

_Result = TypeVar("_Result")

# Connecting and listing the tools of one server.
LIST_TIMEOUT_SECONDS = 15.0
# One tool call, connection included.
CALL_TIMEOUT_SECONDS = 60
# One HTTP answer of a server: a page of tools or a call's result.
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
# The whole listing of one server: every page together, and its tools.
MAX_DISCOVERY_BYTES = 8 * 1024 * 1024
MAX_TOOLS_PER_SERVER = 128
MAX_DISCOVERY_PAGES = 20


@dataclass
class RemoteTool:
    """
    One tool as the server listed it.
    """

    name: str
    remote_name: str
    description: str
    input_schema: Dict[str, Any] = field(default_factory=dict)
    explicitly_read_only: bool = False
    # Checked at listing (ADR-097): every structured result is validated
    # against this one, never against a schema the server sends later.
    output_schema: Optional[Dict[str, Any]] = None


class ResponseTooLarge(Exception):
    """An MCP server sent more than MAX_RESPONSE_BYTES in one answer."""


class DiscoveryTooLarge(Exception):
    """The listing of one server went past its budget (bytes, tools or pages)."""


@dataclass
class _Budget:
    """Bytes left for every answer of one connection together."""

    remaining: int


def _check_host(server_url: str, url: str) -> None:
    """
    Where a connection to an MCP server may go (ADR-086): https, or http on
    this computer; and a host other than the server's own (its OAuth
    authorization server, named by the server) only on public addresses.
    """
    problem = transport_problem(url)
    if problem:
        raise PermissionError(f"{urlsplit(url).netloc}: {problem}")

    host = (urlsplit(url).hostname or "").lower()
    own = (urlsplit(server_url.strip()).hostname or "").lower()
    if _is_loopback(host) and _is_loopback(own):
        return
    # The server's own host is checked too: allowlisting a name does not
    # make every address it may resolve to safe. The pinned proxy checks
    # again at connection time; this check gives the clear error first.

    from app.core.ssrf_protector import SSRFError, SSRFProtector

    try:
        SSRFProtector.resolve_and_validate(host)
    except SSRFError as exc:
        raise PermissionError(f"{host}: not a public address ({exc}).") from exc


def _capped_transport(
    limit: int,
    server_url: str = "",
    proxy_url: Optional[str] = None,
    budget: Optional[_Budget] = None,
) -> Any:
    """
    The HTTP transport of the MCP client, with every answer counted while it
    is read: past `limit` bytes the read stops with ResponseTooLarge (MCP-001),
    and past the connection's `budget` with DiscoveryTooLarge.
    Each request is checked first by `_check_host`. A request to this
    computer, for a server on this computer, goes straight; every other one
    goes through the pinned proxy at `proxy_url`.
    """
    import httpx2

    class CappedStream(httpx2.AsyncByteStream):
        def __init__(self, stream: Any) -> None:
            self._stream = stream

        async def __aiter__(self) -> Any:
            received = 0
            async for chunk in self._stream:
                received += len(chunk)
                if received > limit:
                    raise ResponseTooLarge(
                        f"The MCP server sent more than {limit // 1024} KB in one answer."
                    )
                if budget is not None:
                    budget.remaining -= len(chunk)
                    if budget.remaining < 0:
                        raise DiscoveryTooLarge(
                            f"The MCP server's tool list is larger than {MAX_DISCOVERY_BYTES // (1024 * 1024)} MB."
                        )
                yield chunk

        async def aclose(self) -> None:
            await self._stream.aclose()

    class CappedTransport(httpx2.AsyncBaseTransport):
        def __init__(self) -> None:
            self._inner = httpx2.AsyncHTTPTransport()
            self._pinned = httpx2.AsyncHTTPTransport(proxy=proxy_url) if proxy_url else None
            # The server answered 401: it wants a login (the SDK reports
            # only "an error response").
            self.unauthorized = False

        def _route(self, request: Any) -> Any:
            host = (request.url.host or "").lower()
            own = (urlsplit(server_url.strip()).hostname or "").lower()
            if self._pinned is None or (_is_loopback(host) and _is_loopback(own)):
                return self._inner
            return self._pinned

        async def handle_async_request(self, request: Any) -> Any:
            if server_url:
                await asyncio.to_thread(_check_host, server_url, str(request.url))
            response = await self._route(request).handle_async_request(request)
            if response.status_code == 401:
                self.unauthorized = True
            return httpx2.Response(
                response.status_code,
                headers=response.headers,
                stream=CappedStream(response.stream),
                request=request,
                extensions=response.extensions,
            )

        async def aclose(self) -> None:
            await self._inner.aclose()
            if self._pinned is not None:
                await self._pinned.aclose()

    return CappedTransport()


def _http_client(server_url: str, auth: Any = None, transport: Any = None) -> httpx2.AsyncClient:
    """
    The client of `create_mcp_http_client` (its timeouts, no redirect
    followed by httpx), with the capped transport and the server's login:
    the host's fixed token, else the OAuth sign-in when there is one
    (`auth`, or the silent provider of mcp_oauth).
    """
    import httpx2
    from mcp.shared._httpx_utils import MCP_DEFAULT_SSE_READ_TIMEOUT, MCP_DEFAULT_TIMEOUT

    from .mcp_oauth import provider

    token = token_for(server_url)
    headers = {"Authorization": f"Bearer {token}"} if token else None
    if token is None and auth is None:
        auth = provider(server_url)
    return httpx2.AsyncClient(
        timeout=httpx2.Timeout(MCP_DEFAULT_TIMEOUT, read=MCP_DEFAULT_SSE_READ_TIMEOUT),
        headers=headers,
        auth=auth if token is None else None,
        transport=transport or _capped_transport(MAX_RESPONSE_BYTES, server_url),
    )


async def _with_client(
    server_url: str,
    action: Callable[[Any], Awaitable[_Result]],
    auth: Any = None,
    budget: Optional[_Budget] = None,
) -> _Result:
    """
    Open a connection to the server, run `action(client)`, close it.
    """
    from mcp import Client
    from mcp.client.streamable_http import streamable_http_client

    from app.core.pinned_proxy import PinnedProxy

    problem = transport_problem(server_url)
    if problem:
        raise PermissionError(problem)

    from .mcp_oauth import LoginNeeded

    async with PinnedProxy() as proxy:
        transport = _capped_transport(MAX_RESPONSE_BYTES, server_url, proxy.url, budget)
        try:
            async with _http_client(server_url, auth, transport) as http:
                async with Client(streamable_http_client(server_url, http_client=http)) as client:
                    return await action(client)
        except Exception as exc:
            if transport.unauthorized and not isinstance(exc, LoginNeeded):
                raise LoginNeeded(server_url) from exc
            raise


# The Streamable HTTP protocol version each server agreed on, for the
# Strumenti page: written at listing (see `_list_remote_tools`).
_protocols: Dict[str, Optional[str]] = {}


async def _list_remote_tools(server_url: str, auth: Any = None) -> List[Any]:
    """
    Every tool of a server, within the discovery budget: past the bytes, the
    tools or the pages the listing fails whole, it is never cut short.
    """

    async def list_all(client: Any) -> List[Any]:
        # The version both sides agreed: 2026-07-28 (stateless, discovered)
        # or an older one after the initialize handshake (ADR-097).
        _protocols[_normalize_server_url(server_url)] = getattr(
            getattr(client, "session", None), "protocol_version", None
        )
        tools: List[Any] = []
        cursor: Optional[str] = None
        for _ in range(MAX_DISCOVERY_PAGES):
            page = await client.list_tools(cursor=cursor)
            tools.extend(page.tools)
            if len(tools) > MAX_TOOLS_PER_SERVER:
                raise DiscoveryTooLarge(
                    f"The MCP server lists more than {MAX_TOOLS_PER_SERVER} tools."
                )
            cursor = page.next_cursor
            if not cursor:
                return tools
        raise DiscoveryTooLarge(
            f"The MCP server's tool list goes on past {MAX_DISCOVERY_PAGES} pages."
        )

    return await _with_client(server_url, list_all, auth, _Budget(MAX_DISCOVERY_BYTES))


__all__ = [
    "CALL_TIMEOUT_SECONDS",
    "LIST_TIMEOUT_SECONDS",
    "MAX_DISCOVERY_BYTES",
    "MAX_DISCOVERY_PAGES",
    "MAX_RESPONSE_BYTES",
    "MAX_TOOLS_PER_SERVER",
    "DiscoveryTooLarge",
    "RemoteTool",
    "ResponseTooLarge",
]
