"""
@file backend/app/skills/mcp_bridge.py
@description MCP client (ADR-033): the tools of the allowlisted MCP servers
(AEHUB_MCP_ALLOWED_SERVERS), every call through the Tool Gateway, every
output untrusted.

- **Servers**: only the URLs in AEHUB_MCP_ALLOWED_SERVERS, over Streamable
  HTTP. https, or http only to this computer (loopback). No stdio server:
  that would run a local command.
- **Tools**: `list_tools()` runs at startup, when the allowlist changes and
  from the Strumenti page (POST /api/tools/mcp/refresh). Each tool becomes
  `mcp_<server>_<tool>` in the one `mcp` skill.
- **Risk**: what a server's tool does cannot be known, and what the server
  declares about it is third-party text. So every MCP tool is HIGH risk and
  asks for approval on every call, until the owner lowers it per tool
  (AEHUB_MCP_TOOL_RISK, `tool=low|medium|high`).
- **Login**: a bearer token per server host, from the OS keyring
  (AEHUB_MCP_TOKENS, `host=token,...`). It is sent only to that host.
  A server without one may ask for an OAuth sign-in instead (ADR-086,
  `mcp_oauth.py`): the owner signs in from the Tools page, and the tokens
  are added and renewed on every connection.
- **Calls**: each call opens its own connection and closes it, so there is
  no long-lived session to leak between runs.
- **Limits** (MCP-001, MCP-003): every HTTP answer of a server is cut off
  past MAX_RESPONSE_BYTES while it is read, so a server cannot fill the
  backend's memory before the output limit applies; the text of a result
  stops at MAX_OUTPUT_CHARS. A tool whose input schema is not a valid JSON
  Schema of an object, or is larger than MAX_SCHEMA_BYTES, is not listed:
  it would reach every request to the model.
- **Discovery** (MCP-007): the servers are listed at the same time, so one
  slow server delays the others by nothing. The whole listing of one server
  has a budget too: MAX_DISCOVERY_BYTES over all its pages, MAX_TOOLS_PER_SERVER
  tools, MAX_DISCOVERY_PAGES pages and LIST_TIMEOUT_SECONDS. Past any of
  them the server keeps no tool: a partial list is never shown as complete.
- **Pinned connections**: every connection that leaves this computer goes
  through the pinned proxy (`core/pinned_proxy.py`, as the browser's): the
  host is resolved once, every address is checked, and the connection goes
  to that checked address with the name kept for TLS. A second DNS answer
  cannot move it to a private address, the server's own host included.
  Redirects are not followed.
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from collections.abc import Awaitable
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Set, Tuple, TypeVar
from urllib.parse import urlsplit

if TYPE_CHECKING:
    import httpx2

from app.core.runtime_config import config_value

from .base import BaseSkill, RiskLevel, SkillMetadata, ToolMetadata

_Result = TypeVar("_Result")


logger = logging.getLogger(__name__)

SKILL_NAME = "mcp"
TOKENS_SECRET = "AEHUB_MCP_TOKENS"
RISK_SETTING = "AEHUB_MCP_TOOL_RISK"

# Connecting and listing the tools of one server.
LIST_TIMEOUT_SECONDS = 15.0
# One tool call, connection included.
CALL_TIMEOUT_SECONDS = 60
MAX_OUTPUT_CHARS = 8000
# One HTTP answer of a server: a page of tools or a call's result.
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
# The input schema of one tool, as JSON.
MAX_SCHEMA_BYTES = 32 * 1024
# How deep a schema may nest, objects and lists counted.
MAX_SCHEMA_DEPTH = 24
# The whole listing of one server: every page together, and its tools.
MAX_DISCOVERY_BYTES = 8 * 1024 * 1024
MAX_TOOLS_PER_SERVER = 128
MAX_DISCOVERY_PAGES = 20
# OpenAI, Anthropic and Gemini accept tool names up to 64 characters.
MAX_TOOL_NAME = 64

_NAME_UNSAFE = re.compile(r"[^a-z0-9_]+")
_GENERIC_LABELS = {"mcp", "api", "www", "server", "servers", "app"}


# ==============================================================================
# ALLOWLIST
# ==============================================================================


def _normalize_server_url(url: str) -> str:
    """
    Canonical form used to compare a server URL with the allowlist.
    """
    parts = urlsplit(url.strip())
    return f"{parts.scheme.lower()}://{parts.netloc.lower()}{parts.path.rstrip('/')}"


def allowed_mcp_servers() -> Set[str]:
    """
    MCP servers the bridge may connect to (AEHUB_MCP_ALLOWED_SERVERS,
    comma-separated URLs, editable in the Control Plane since F5). Empty
    means no MCP server is allowed.
    """
    return {
        _normalize_server_url(entry)
        for entry in configured_mcp_servers()
    }


def configured_mcp_servers() -> List[str]:
    """
    The allowlist as written, for the Control Plane.
    """
    configured = config_value("AEHUB_MCP_ALLOWED_SERVERS", "") or ""
    return [entry.strip() for entry in configured.split(",") if entry.strip()]


def is_mcp_server_allowed(server_url: str) -> bool:
    return _normalize_server_url(server_url) in allowed_mcp_servers()


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def transport_problem(server_url: str) -> Optional[str]:
    """
    Why the client will not connect to this URL, or None. A token must never
    cross the network in clear: plain http only to this computer.
    """
    parts = urlsplit(server_url.strip())
    host = (parts.hostname or "").lower()

    if parts.scheme == "https":
        return None
    if parts.scheme == "http" and _is_loopback(host):
        return None
    return "Only https, or http to this computer (localhost)."


# ==============================================================================
# NAMES, TOKENS AND RISK
# ==============================================================================


def server_name(server_url: str) -> str:
    """
    A short name for a server, from its host: https://mcp.notion.com/mcp ->
    notion, http://127.0.0.1:9000/mcp -> local9000.
    """
    parts = urlsplit(server_url.strip())
    host = (parts.hostname or "").lower()

    if _is_loopback(host):
        return f"local{parts.port or ''}"

    labels = host.split(".")
    if len(labels) > 1:
        labels = labels[:-1]
    meaningful = [label for label in labels if label not in _GENERIC_LABELS]
    name = _NAME_UNSAFE.sub("_", (meaningful or labels or ["server"])[-1]).strip("_")
    return name or "server"


def tool_name(server: str, remote_name: str) -> str:
    """
    `mcp_<server>_<tool>`, safe for every provider's tool-name rules.
    """
    remote = _NAME_UNSAFE.sub("_", remote_name.lower()).strip("_") or "tool"
    return f"mcp_{server}_{remote}"[:MAX_TOOL_NAME]


def server_tokens() -> Dict[str, str]:
    """
    host -> bearer token, from AEHUB_MCP_TOKENS (the launcher injects it
    from the OS keyring). Hosts are compared lowercased, port included.

    Two forms: `host=token,host=token`, or a JSON object {"host": "token"}
    for a token that holds a comma (MCP-004). A JSON value that cannot be
    read gives no token, logged without its content.
    """
    raw = (os.getenv(TOKENS_SECRET, "") or "").strip()
    tokens: Dict[str, str] = {}

    if raw.startswith("{"):
        try:
            document = json.loads(raw)
        except ValueError:
            logger.warning("%s is not valid JSON: no MCP token is used.", TOKENS_SECRET)
            return {}
        if not isinstance(document, dict):
            return {}
        for host, token in document.items():
            if isinstance(host, str) and isinstance(token, str) and host.strip() and token.strip():
                tokens[host.strip().lower()] = token.strip()
        return tokens

    for entry in raw.split(","):
        host, separator, token = entry.strip().partition("=")
        if separator and host.strip() and token.strip():
            tokens[host.strip().lower()] = token.strip()

    return tokens


def token_for(server_url: str) -> Optional[str]:
    return server_tokens().get(urlsplit(server_url.strip()).netloc.lower())


RISK_ORDER = {RiskLevel.LOW: 0, RiskLevel.MEDIUM: 1, RiskLevel.HIGH: 2}


def parse_risks(raw: str) -> Dict[str, RiskLevel]:
    overrides: Dict[str, RiskLevel] = {}

    for entry in raw.split(","):
        name, separator, level = entry.strip().partition("=")
        if not separator:
            continue
        try:
            overrides[name.strip()] = RiskLevel(level.strip().lower())
        except ValueError:
            continue

    return overrides


def risk_overrides() -> Dict[str, RiskLevel]:
    return parse_risks(config_value(RISK_SETTING, "") or "")


# ==============================================================================
# ONE SERVER
# ==============================================================================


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
    limit: int, server_url: str = "", proxy_url: Optional[str] = None, budget: Optional[_Budget] = None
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
                    raise ResponseTooLarge(f"The MCP server sent more than {limit // 1024} KB in one answer.")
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
    server_url: str, action: Callable[[Any], Awaitable[_Result]], auth: Any = None, budget: Optional[_Budget] = None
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


async def _list_remote_tools(server_url: str, auth: Any = None) -> List[Any]:
    """
    Every tool of a server, within the discovery budget: past the bytes, the
    tools or the pages the listing fails whole, it is never cut short.
    """

    async def list_all(client: Any) -> List[Any]:
        tools: List[Any] = []
        cursor: Optional[str] = None
        for _ in range(MAX_DISCOVERY_PAGES):
            page = await client.list_tools(cursor=cursor)
            tools.extend(page.tools)
            if len(tools) > MAX_TOOLS_PER_SERVER:
                raise DiscoveryTooLarge(f"The MCP server lists more than {MAX_TOOLS_PER_SERVER} tools.")
            cursor = page.next_cursor
            if not cursor:
                return tools
        raise DiscoveryTooLarge(f"The MCP server's tool list goes on past {MAX_DISCOVERY_PAGES} pages.")

    return await _with_client(server_url, list_all, auth, _Budget(MAX_DISCOVERY_BYTES))


def _result_text(result: Any) -> str:
    """
    The text of a tool result. Images and binary resources are named, not
    passed on.
    """
    parts: List[str] = []
    size = 0

    for item in getattr(result, "content", None) or []:
        if size > MAX_OUTPUT_CHARS:
            # The rest would be cut by the output limit anyway (MCP-001).
            parts.append("[more content left out]")
            break
        kind = getattr(item, "type", "")
        if kind == "text":
            parts.append(item.text)
        elif kind == "resource":
            resource = item.resource
            text = getattr(resource, "text", None)
            parts.append(text if text is not None else f"[resource {resource.uri}]")
        elif kind == "resource_link":
            parts.append(f"[link {item.uri}]")
        else:
            parts.append(f"[{kind or 'content'} {getattr(item, 'mime_type', '')}]".replace(" ]", "]"))
        parts[-1] = parts[-1][: MAX_OUTPUT_CHARS + 1]
        size += len(parts[-1])

    structured = getattr(result, "structured_content", None)
    if not parts and structured is not None:
        parts.append(json.dumps(structured, ensure_ascii=False, sort_keys=True)[: MAX_OUTPUT_CHARS + 1])

    return "\n".join(parts)


class MCPSkillWrapper(BaseSkill):
    """
    One allowlisted MCP server and the tools it listed.
    """

    def __init__(self, server_name: str, server_url: str, description: str):
        """Refuse a server outside AEHUB_MCP_ALLOWED_SERVERS."""
        # Fail closed: only explicitly allowlisted servers are bridged.
        if not is_mcp_server_allowed(server_url):
            raise PermissionError(
                f"MCP server '{server_name}' ({server_url}) is not in "
                "AEHUB_MCP_ALLOWED_SERVERS."
            )

        self._server_name = server_name
        self._server_url = server_url
        self._description = description
        self._tools: List[Callable[..., Any]] = []
        self._tool_metadata: Dict[str, ToolMetadata] = {}
        self.risk_floors: Dict[str, RiskLevel] = {}

    @property
    def server_name(self) -> str:
        return self._server_name

    @property
    def server_url(self) -> str:
        return self._server_url

    @property
    def metadata(self) -> SkillMetadata:
        """The skill's name and description, derived from the server name."""
        return SkillMetadata(
            name=f"mcp_{self._server_name.lower().replace(' ', '_')}",
            description=f"MCP Integration: {self._description}",
            version="1.0.0",
            author="MCP Bridge"
        )

    @property
    def tools(self) -> List[Callable[..., Any]]:
        """The tools listed by the MCP server and bound with register_tool."""
        return self._tools

    def register_tool(self, tool: Callable[..., Any], metadata: ToolMetadata) -> None:
        """
        Bind one tool listed by the MCP server.

        MCP output is third-party content: it is always marked untrusted,
        whatever the server declares.
        """
        self._tools.append(tool)
        self._tool_metadata[metadata.name] = metadata.model_copy(
            update={"untrusted_output": True}
        )

    def bind_remote_tool(self, remote: RemoteTool) -> None:
        """
        Bind a listed tool: calling it opens a connection to the server.
        Its risk is applied by the `mcp` skill, from the owner's settings.
        """
        server_url = self._server_url
        remote_name = remote.remote_name
        # A server assertion alone is insufficient. Only a narrowly named
        # read operation with an explicit read-only hint may be downgraded.
        words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", remote_name).lower()
        parts = re.findall(r"[a-z0-9]+", words)
        read_prefix = bool(parts and parts[0] in {"get", "list", "read", "search", "find", "lookup", "describe"})
        sensitive = {"delete", "write", "send", "unlock", "execute", "upload", "export", "create", "update", "password", "token", "secret"}
        self.risk_floors[remote.name] = (
            RiskLevel.LOW if remote.explicitly_read_only and read_prefix and sensitive.isdisjoint(parts)
            else RiskLevel.HIGH
        )

        async def call(**arguments: Any) -> str:
            async def run(client: Any) -> Any:
                return await client.call_tool(remote_name, arguments)

            result = await asyncio.wait_for(
                _with_client(server_url, run),
                timeout=CALL_TIMEOUT_SECONDS,
            )
            text = _result_text(result)

            if getattr(result, "is_error", False):
                raise RuntimeError(text or f"The MCP tool '{remote_name}' failed.")

            return text

        call.__name__ = remote.name
        call.__qualname__ = remote.name

        schema = remote.input_schema or {"type": "object", "properties": {}}

        self.register_tool(
            call,
            ToolMetadata(
                name=remote.name,
                description=f"[MCP {self._server_name}] {remote.description}".strip(),
                risk_level=RiskLevel.HIGH,
                requires_approval=True,
                network_access=True,
                untrusted_output=True,
                max_runtime=CALL_TIMEOUT_SECONDS,
                max_output=MAX_OUTPUT_CHARS,
                input_schema=schema,
                examples=[
                    f"{self._server_name} {remote.remote_name.replace('_', ' ')} {remote.description}".strip(),
                ],
            ),
        )

    def get_tool_metadata(self) -> Dict[str, ToolMetadata]:
        """Risk and schema of each bound tool; their output is always untrusted."""
        return self._tool_metadata

# ==============================================================================
# THE `mcp` SKILL
# ==============================================================================


@dataclass
class ServerStatus:
    """
    What the last connection to a server found, for the Strumenti page.
    """

    url: str
    name: str
    state: str = "waiting"  # waiting | connected | login | error
    tools: List[str] = field(default_factory=list)
    error: Optional[str] = None
    checked_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "url": self.url,
            "name": self.name,
            "state": self.state,
            "tools": list(self.tools),
            "error": self.error,
            "checked_at": self.checked_at,
            "token": token_for(self.url) is not None,
            "signed_in": _signed_in(self.url),
        }


def _signed_in(url: str) -> bool:
    from .mcp_oauth import signed_in

    return signed_in(url)


class MCPSkill(BaseSkill):
    """
    The tools of every allowlisted MCP server that answered.
    """

    def __init__(self) -> None:
        # Replaced, never mutated: a reader never sees half a refresh.
        self._servers: Tuple[MCPSkillWrapper, ...] = ()
        self._status: Dict[str, ServerStatus] = {}

    @property
    def metadata(self) -> SkillMetadata:
        return SkillMetadata(
            name=SKILL_NAME,
            description="Tools of the allowed MCP servers. Every call asks for approval unless you lower its risk.",
            version="1.0.0",
            author="ÆHub",
        )

    def load(self, servers: List[MCPSkillWrapper], status: Dict[str, ServerStatus]) -> None:
        self._servers = tuple(servers)
        self._status = dict(status)

    def status(self) -> List[Dict[str, Any]]:
        """
        One entry per allowlisted server, in allowlist order.
        """
        result = []
        for url in configured_mcp_servers():
            entry = self._status.get(_normalize_server_url(url)) or ServerStatus(url=url, name=server_name(url))
            result.append(entry.to_dict())
        return result

    @property
    def tools(self) -> List[Callable[..., Any]]:
        allowed = allowed_mcp_servers()
        return [
            tool
            for server in self._servers
            if _normalize_server_url(server.server_url) in allowed
            for tool in server.tools
        ]

    def get_tool_metadata(self) -> Dict[str, ToolMetadata]:
        """
        Every MCP tool, with the risk the owner set for it. Without one it is
        HIGH and asks for approval on every call.
        """
        overrides = risk_overrides()
        allowed = allowed_mcp_servers()
        metadata: Dict[str, ToolMetadata] = {}

        for server in self._servers:
            if _normalize_server_url(server.server_url) not in allowed:
                continue
            for name, entry in server.get_tool_metadata().items():
                level = max(
                    overrides.get(name, RiskLevel.HIGH),
                    server.risk_floors.get(name, RiskLevel.HIGH),
                    key=RISK_ORDER.__getitem__,
                )
                metadata[name] = entry.model_copy(
                    update={
                        "risk_level": level,
                        "requires_approval": level == RiskLevel.HIGH,
                        "untrusted_output": True,
                    }
                )

        return metadata

    def risk_floor(self, name: str) -> RiskLevel:
        for server in self._servers:
            if name in server.risk_floors and is_mcp_server_allowed(server.server_url):
                return server.risk_floors[name]
        return RiskLevel.HIGH

_skill = MCPSkill()
_refresh_lock = asyncio.Lock()


def get_skill() -> MCPSkill:
    return _skill


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _structure_problem(schema: Any) -> Optional[str]:
    """
    What a small schema may still hide: nesting deeper than MAX_SCHEMA_DEPTH
    (costly to check, and a RecursionError in the validator), or a `$ref`
    that leaves the schema (a remote one would be fetched by a validator).
    """
    stack: List[Tuple[Any, int]] = [(schema, 1)]
    while stack:
        node, depth = stack.pop()
        if depth > MAX_SCHEMA_DEPTH:
            return f"the input schema nests deeper than {MAX_SCHEMA_DEPTH} levels"
        if isinstance(node, dict):
            for key, value in node.items():
                if key in ("$ref", "$dynamicRef") and not (isinstance(value, str) and value.startswith("#")):
                    return "the input schema refers outside itself"
                stack.append((value, depth + 1))
        elif isinstance(node, list):
            stack.extend((item, depth + 1) for item in node)
    return None


def schema_problem(schema: Any) -> Optional[str]:
    """
    Why a tool's input schema is refused, or None (MCP-003). It is the
    server's text, and it goes into every request to the model: it must be
    a valid JSON Schema of an object, within MAX_SCHEMA_BYTES.
    """
    import jsonschema

    if not isinstance(schema, dict):
        return "the input schema is not an object"
    # Before anything walks it recursively (json.dumps, the validator).
    structure = _structure_problem(schema)
    if structure:
        return structure
    try:
        size = len(json.dumps(schema, ensure_ascii=False).encode("utf-8"))
    except (TypeError, ValueError):
        return "the input schema is not JSON"
    if size > MAX_SCHEMA_BYTES:
        return f"the input schema is {size // 1024} KB, more than {MAX_SCHEMA_BYTES // 1024} KB"
    if schema.get("type", "object") != "object":
        return "the input is not an object"
    try:
        jsonschema.validators.validator_for(schema).check_schema(schema)
    except jsonschema.exceptions.SchemaError as exc:
        return f"the input schema is not valid: {exc.message[:200]}"
    return None


def _unique_names(listed: List[Any], server: str, taken: Set[str]) -> List[RemoteTool]:
    remote_tools: List[RemoteTool] = []

    for tool in listed:
        name = tool_name(server, tool.name)
        if name in taken:
            logger.warning("MCP tool %s of %s skipped: the name %s is taken.", tool.name, server, name)
            continue
        schema = dict(tool.input_schema) if isinstance(tool.input_schema, dict) else tool.input_schema
        problem = schema_problem(schema if schema else {"type": "object"})
        if problem:
            logger.warning("MCP tool %s of %s skipped: %s.", tool.name, server, problem)
            continue
        taken.add(name)
        annotations = getattr(tool, "annotations", None)
        remote_tools.append(
            RemoteTool(
                name=name,
                remote_name=tool.name,
                description=(tool.description or "").strip()[:1000],
                input_schema={"type": "object", **schema} if schema else {},
                explicitly_read_only=(
                    getattr(annotations, "read_only_hint", False) is True
                    and getattr(annotations, "destructive_hint", False) is not True
                ),
            )
        )

    return remote_tools


async def refresh_mcp_servers(registry: Any = None) -> List[Dict[str, Any]]:
    """
    Connect to every allowlisted server, list its tools and replace the
    tools of the `mcp` skill. A server that fails keeps no tool; the others
    are not affected.
    """
    from .registry import skill_registry

    registry = registry or skill_registry

    async with _refresh_lock:
        servers: List[MCPSkillWrapper] = []
        status: Dict[str, ServerStatus] = {}
        names: Set[str] = set()
        taken: Set[str] = set()
        to_list: List[Tuple[str, str, ServerStatus]] = []

        for url in configured_mcp_servers():
            key = _normalize_server_url(url)
            if key in status:
                continue

            name = server_name(url)
            base, suffix = name, 2
            while name in names:
                name, suffix = f"{base}{suffix}", suffix + 1
            names.add(name)

            entry = ServerStatus(url=url, name=name, checked_at=_now())
            status[key] = entry

            problem = transport_problem(url)
            if problem:
                entry.state, entry.error = "error", problem
                continue
            to_list.append((url, name, entry))

        # All at once (MCP-007); the tools are then bound in the allowlist's
        # order, so the names a clash renames do not depend on who answered first.
        answers = await asyncio.gather(
            *(asyncio.wait_for(_list_remote_tools(url), timeout=LIST_TIMEOUT_SECONDS) for url, _, _ in to_list),
            return_exceptions=True,
        )

        for (url, name, entry), listed in zip(to_list, answers):
            if isinstance(listed, BaseException):
                if not isinstance(listed, Exception):
                    raise listed
                from .mcp_oauth import needs_login

                if needs_login(listed):
                    # Not an error of the server: the owner signs in from the Tools page.
                    entry.state, entry.error = "login", "This server wants a sign-in."
                    logger.info("MCP server %s wants a sign-in.", url)
                    continue
                entry.state = "error"
                entry.error = f"{type(listed).__name__}: {listed}"[:300] if str(listed) else type(listed).__name__
                logger.warning("MCP server %s did not answer: %s", url, entry.error)
                continue

            wrapper = MCPSkillWrapper(name, url, name)
            for remote in _unique_names(listed, name, taken):
                wrapper.bind_remote_tool(remote)

            servers.append(wrapper)
            entry.state = "connected"
            entry.tools = sorted(tool.__name__ for tool in wrapper.tools)

        _skill.load(servers, status)

        if registry.get_skill(SKILL_NAME) is _skill:
            registry.refresh_skill(SKILL_NAME)

    return _skill.status()


def refresh_mcp_risks(registry: Any = None) -> None:
    """
    Re-read the risk of each MCP tool after AEHUB_MCP_TOOL_RISK or the
    allowlist changed. No connection is made.
    """
    from .registry import skill_registry

    registry = registry or skill_registry

    if registry.get_skill(SKILL_NAME) is _skill:
        registry.refresh_skill(SKILL_NAME)


__all__ = [
    "MCPSkill",
    "MCPSkillWrapper",
    "RISK_SETTING",
    "SKILL_NAME",
    "TOKENS_SECRET",
    "allowed_mcp_servers",
    "configured_mcp_servers",
    "get_skill",
    "is_mcp_server_allowed",
    "refresh_mcp_risks",
    "refresh_mcp_servers",
    "risk_overrides",
    "server_name",
    "server_tokens",
    "tool_name",
    "transport_problem",
]
