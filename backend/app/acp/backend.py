"""
@file backend/app/acp/backend.py
@description The running ÆHub as the ACP bridge sees it (ADR-098): the same
HTTP routes the Nucleo uses, signed in with a device key (ADR-089).

- sign in: POST /api/v1/session, whose session cookie is then sent by hand
  (an httpx jar would drop a `Secure` cookie on plain loopback http);
- a command: POST /api/orchestrator/ask, "live" and written only;
- approvals: GET /api/approvals and POST /api/approvals/{id};
- stop: POST /api/runs/{id}/cancel;
- events: GET /api/events?scope=workspace, Server-Sent Events.

Errors reach the editor as short sentences; no key, cookie or token is ever
part of one.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

SESSION_COOKIE = "aehub_session_token"

# The command endpoint waits up to 45 s for the answer, then says "working"
# (ADR-050): the request never needs longer than this.
ASK_TIMEOUT_SECONDS = 120.0
CALL_TIMEOUT_SECONDS = 20.0


class BackendError(Exception):
    """ÆHub could not be reached or refused the request; the text is for the user."""


class Unauthorized(BackendError):
    """The device key or its session is not (or no longer) valid."""


class Aehub:
    """An HTTP client of one ÆHub, signed in as one device."""

    def __init__(
        self,
        base_url: str,
        key: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._key = key
        self._cookie = ""
        self._http = httpx.AsyncClient(
            base_url=self.base_url,
            transport=transport,
            timeout=httpx.Timeout(CALL_TIMEOUT_SECONDS),
            follow_redirects=False,
            # The editor's proxy settings are not ÆHub's: loopback stays local.
            trust_env=False,
        )

    async def close(self) -> None:
        await self._http.aclose()

    def _headers(self) -> dict[str, str]:
        return {"Cookie": f"{SESSION_COOKIE}={self._cookie}"} if self._cookie else {}

    def _unreachable(self) -> BackendError:
        return BackendError(f"ÆHub is not answering at {self.base_url}: start it and try again.")

    async def sign_in(self) -> None:
        try:
            response = await self._http.post("/api/v1/session", json={"key": self._key})
        except httpx.HTTPError as error:
            raise self._unreachable() from error
        if response.status_code == 401:
            raise Unauthorized("The ÆHub device key was refused: it may have been revoked.")
        if response.status_code == 429:
            raise BackendError(_detail(response) or "Too many wrong keys: try again later.")
        if response.status_code >= 400:
            raise BackendError(
                _detail(response) or f"ÆHub refused the sign-in ({response.status_code})."
            )
        cookie = response.cookies.get(SESSION_COOKIE)
        if not cookie:
            raise BackendError("ÆHub did not open a session.")
        self._cookie = cookie

    async def _call(
        self, method: str, path: str, *, retry: bool = True, **kwargs: Any
    ) -> httpx.Response:
        """One request; a lapsed session is signed in again once."""
        if not self._cookie:
            await self.sign_in()
        try:
            response = await self._http.request(method, path, headers=self._headers(), **kwargs)
        except httpx.TimeoutException as error:
            raise BackendError("ÆHub took too long to answer.") from error
        except httpx.HTTPError as error:
            raise self._unreachable() from error
        if response.status_code == 401 and retry:
            # Refused before it ran: asking again cannot run anything twice.
            self._cookie = ""
            return await self._call(method, path, retry=False, **kwargs)
        if response.status_code == 401:
            raise Unauthorized("ÆHub closed the session of this editor.")
        return response

    async def ask(
        self,
        text: str,
        conversation: str,
        command_id: str,
        attachments: list[tuple[str, bytes, str]],
    ) -> dict[str, Any]:
        """Send a command of the conversation; the reply of the endpoint."""
        form = {
            "text": text,
            "conversation": conversation,
            "command_id": command_id,
            "delivery": "live",
            "output": "text",
        }
        files = [("attachments", (name, data, mime)) for name, data, mime in attachments]
        response = await self._call(
            "POST",
            "/api/orchestrator/ask",
            data=form,
            files=files or None,
            timeout=ASK_TIMEOUT_SECONDS,
        )
        if response.status_code >= 400:
            raise BackendError(
                _detail(response) or f"ÆHub could not run the command ({response.status_code})."
            )
        body = response.json()
        return body if isinstance(body, dict) else {}

    async def pending_approvals(self) -> list[dict[str, Any]]:
        response = await self._call("GET", "/api/approvals")
        if response.status_code >= 400:
            raise BackendError(_detail(response) or "The pending approvals could not be read.")
        body = response.json()
        return [item for item in body if isinstance(item, dict)] if isinstance(body, list) else []

    async def decide(self, approval_id: str, decision: str) -> bool:
        """Record allow or deny; False when the request was already closed or is gone."""
        response = await self._call(
            "POST", f"/api/approvals/{approval_id}", json={"decision": decision}
        )
        if response.status_code in (404, 409):
            return False
        if response.status_code >= 400:
            raise BackendError(_detail(response) or "The decision was not recorded.")
        return True

    async def cancel_run(self, run_id: str) -> None:
        response = await self._call("POST", f"/api/runs/{run_id}/cancel")
        if response.status_code >= 400 and response.status_code != 404:
            raise BackendError(_detail(response) or "The run could not be stopped.")

    async def events(self) -> AsyncIterator[dict[str, Any]]:
        """The workspace's live events, until the stream ends."""
        if not self._cookie:
            await self.sign_in()
        try:
            async with self._http.stream(
                "GET",
                "/api/events",
                params={"scope": "workspace"},
                headers=self._headers(),
                timeout=httpx.Timeout(CALL_TIMEOUT_SECONDS, read=None),
            ) as response:
                if response.status_code == 401:
                    self._cookie = ""
                    raise Unauthorized("ÆHub closed the session of this editor.")
                if response.status_code >= 400:
                    raise BackendError(f"ÆHub refused the event stream ({response.status_code}).")
                async for line in response.aiter_lines():
                    event = parse_sse_line(line)
                    if event is not None:
                        yield event
        except httpx.HTTPError as error:
            raise self._unreachable() from error


def parse_sse_line(line: str) -> dict[str, Any] | None:
    """The event of one `data:` line; None for comments, other fields and damage."""
    if not line.startswith("data:"):
        return None
    try:
        event = json.loads(line[5:].strip())
    except ValueError:
        return None
    if not isinstance(event, dict) or not isinstance(event.get("type"), str):
        return None
    data = event.get("data")
    return {"type": event["type"], "data": data if isinstance(data, dict) else {}}


def _detail(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return ""
    detail = body.get("detail") if isinstance(body, dict) else None
    return detail if isinstance(detail, str) else ""


__all__ = ["Aehub", "BackendError", "Unauthorized", "parse_sse_line"]
