"""
@file backend/app/core/pinned_proxy.py
@description DNS pinning for the browser (Z5, ADR-061): a one-use HTTP proxy
on loopback that resolves each host once, checks every address with
SSRFProtector, and connects to exactly the address it checked.

Before, the route guard resolved a name and the browser resolved it again to
connect: a name could answer public to the check and private to the browser
(DNS rebinding). Through this proxy the address that is checked is the one
that is used. HTTPS goes through CONNECT, so TLS stays end to end with the
site's own name (SNI and certificate unchanged); plain HTTP is forwarded to
the same pinned address with the Host header untouched.
"""

from __future__ import annotations

import asyncio
import logging
import urllib.parse
from typing import Optional, Self, Tuple

from app.core.ssrf_protector import SSRFError, SSRFProtector

logger = logging.getLogger(__name__)

MAX_HEAD = 64 * 1024
IDLE_SECONDS = 60
CONNECT_SECONDS = 15
REFUSED = b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
BAD = b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
HOP_HEADERS = (b"proxy-connection", b"proxy-authorization", b"connection", b"keep-alive")


async def pinned_address(host: str) -> str:
    """The one checked address of a host; SSRFError when any of its records is not public."""
    return await asyncio.to_thread(SSRFProtector.resolve_and_validate, host)


def _target(method: bytes, target: bytes) -> Tuple[str, int, bytes]:
    """Host, port and origin-form path of a proxy request line."""
    text = target.decode("ascii")
    if method == b"CONNECT":
        parsed = urllib.parse.urlsplit(f"//{text}")
        if not parsed.hostname or not parsed.port:
            raise ValueError("CONNECT needs host:port")
        return parsed.hostname, parsed.port, b""
    parsed = urllib.parse.urlsplit(text)
    if parsed.scheme != "http" or not parsed.hostname:
        raise ValueError("Only absolute http:// URLs go through the proxy without CONNECT")
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    return parsed.hostname, parsed.port or 80, path.encode("ascii")


async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while True:
            chunk = await asyncio.wait_for(reader.read(65536), timeout=IDLE_SECONDS)
            if not chunk:
                break
            writer.write(chunk)
            await writer.drain()
    except (asyncio.TimeoutError, ConnectionError, OSError):
        pass
    finally:
        try:
            writer.close()
        except Exception:  # noqa: BLE001 - already closed
            pass


class PinnedProxy:
    """`async with PinnedProxy() as proxy:` then `proxy.url` for the browser."""

    def __init__(self) -> None:
        self._server: Optional[asyncio.base_events.Server] = None
        self.port = 0
        self.refused: list[str] = []

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    async def __aenter__(self) -> Self:
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *exc: object) -> None:
        if self._server is not None:
            self._server.close()
            try:
                await asyncio.wait_for(self._server.wait_closed(), timeout=5)
            except asyncio.TimeoutError:
                pass

    async def _handle(
        self, client_reader: asyncio.StreamReader, client_writer: asyncio.StreamWriter
    ) -> None:
        upstream_writer: Optional[asyncio.StreamWriter] = None
        try:
            try:
                head = await asyncio.wait_for(
                    client_reader.readuntil(b"\r\n\r\n"), timeout=IDLE_SECONDS
                )
            except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, asyncio.TimeoutError):
                return
            if len(head) > MAX_HEAD:
                client_writer.write(BAD)
                return
            request_line, _, rest = head.partition(b"\r\n")
            parts = request_line.split(b" ")
            if len(parts) != 3:
                client_writer.write(BAD)
                return
            method, target, version = parts
            try:
                host, port, path = _target(method, target)
            except (ValueError, UnicodeDecodeError):
                client_writer.write(BAD)
                return
            try:
                address = await pinned_address(host)
            except SSRFError as exc:
                self.refused.append(host)
                logger.warning("Browser request blocked at connect time: %s", exc)
                client_writer.write(REFUSED)
                return

            upstream_reader, upstream = await asyncio.wait_for(
                asyncio.open_connection(address, port), timeout=CONNECT_SECONDS
            )
            upstream_writer = upstream
            if method == b"CONNECT":
                client_writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            else:
                # One request per connection: the browser cannot reuse it for another host.
                headers = [
                    line
                    for line in rest.split(b"\r\n")
                    if line and line.split(b":", 1)[0].strip().lower() not in HOP_HEADERS
                ]
                upstream.write(
                    b"\r\n".join(
                        [
                            b" ".join([method, path, version]),
                            *headers,
                            b"Connection: close",
                            b"",
                            b"",
                        ]
                    )
                )
            await client_writer.drain()
            await asyncio.gather(
                _pipe(client_reader, upstream), _pipe(upstream_reader, client_writer)
            )
        except (OSError, asyncio.TimeoutError) as exc:
            logger.debug("Browser proxy connection failed: %s", exc)
            try:
                client_writer.write(
                    b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
                )
            except Exception:  # noqa: BLE001 - client already gone
                pass
        finally:
            for writer in (client_writer, upstream_writer):
                if writer is not None:
                    try:
                        writer.close()
                    except Exception:  # noqa: BLE001 - already closed
                        pass
