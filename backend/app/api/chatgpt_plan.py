"""
@file backend/app/api/chatgpt_plan.py
@description The owner's ChatGPT plan as a model provider (ADR-092), from SETTINGS.

GET    /api/models/chatgpt          connected or not, the account, plan use,
                                    the last limit the plan reported
POST   /api/models/chatgpt/connect  start "Continue with ChatGPT": the
                                    address of OpenAI's page (owner only)
GET    /auth/callback               where OpenAI sends the browser back
DELETE /api/models/chatgpt          disconnect (owner only)

OpenAI only accepts a loopback callback, `http://127.0.0.1:<port>/auth/
callback`, so the sign-in works where the browser reaches this API on this
computer (the desktop app, Docker, or a Tailcat forward to 127.0.0.1); not
from a codespace's public address. The callback is outside /api/: the
session cookie belongs to `localhost`, and the browser comes back to
127.0.0.1. The one-time `state` of the attempt is what ties it to the
owner. Connecting and disconnecting are written to the audit chain; the
tokens never are.
"""

from __future__ import annotations

import asyncio
import html
import json
import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field

from app.api.callback_url import desktop_done
from app.api.shapes import Shape
from app.core.security import Principal, is_origin_allowed, resolve_principal
from app.domain.models.identity import RoleEnum
from app.llm_config import chatgpt_plan

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/models/chatgpt", tags=["settings"])
callback_router = APIRouter(tags=["settings"])

RETURN_PATH = "/control-plane/settings"
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}


class ChatGPTConnectRequest(BaseModel):
    origin: str = Field(default="", max_length=300)


class ChatGPTLimit(Shape):
    kind: str
    code: str
    at: float


class ChatGPTUsageWindow(Shape):
    name: str
    used_percent: Optional[float]
    window_minutes: Optional[int]
    resets_in_seconds: Optional[int]


class ChatGPTPlan(Shape):
    connected: bool
    email: Optional[str]
    plan_usage: bool
    storage: str
    limit: Optional[ChatGPTLimit]
    windows: List[ChatGPTUsageWindow]
    windows_at: Optional[float]
    usage_page: str


class ChatGPTConnect(Shape):
    url: str


class ChatGPTDisconnected(Shape):
    disconnected: bool
    revoked: bool


def _owner(principal: Principal) -> None:
    if principal.role != RoleEnum.ADMIN:
        raise HTTPException(status_code=403, detail="Only the owner can connect the ChatGPT plan.")


def _audit(owner_id: str, workspace_id: str, action: str, detail: Dict[str, Any]) -> None:
    from app.core.db import SessionLocal
    from app.runtime.audit_chain import append_audit_record

    with SessionLocal() as db:
        append_audit_record(
            db,
            session_id="control-plane",
            principal_id=owner_id or "owner",
            workspace_id=workspace_id,
            tool_name=f"chatgpt_plan.{action}",
            risk="medium",
            decision="ALLOW",
            success=True,
            execution_result=json.dumps(detail, sort_keys=True),
        )


@router.get("", response_model=ChatGPTPlan)
async def chatgpt_plan_status(principal: Principal = Depends(resolve_principal)) -> Dict[str, Any]:
    del principal
    return chatgpt_plan.status()


@router.post("/connect", response_model=ChatGPTConnect)
async def chatgpt_connect(
    body: ChatGPTConnectRequest, request: Request, principal: Principal = Depends(resolve_principal)
) -> Dict[str, Any]:
    _owner(principal)
    # After the sign-in the browser goes back only to one of our pages (ADR-064).
    origin = (request.headers.get("origin") or body.origin or "").rstrip("/")
    if not origin.startswith(("http://", "https://")):
        raise HTTPException(status_code=422, detail="The page's origin is missing.")
    if not is_origin_allowed(origin):
        raise HTTPException(
            status_code=403, detail="That page is not an origin of ÆHub (AEHUB_ALLOWED_ORIGINS)."
        )

    # OpenAI sends the browser back to 127.0.0.1 on this API's own port.
    host = (request.url.hostname or "").lower()
    port = request.url.port or (443 if request.url.scheme == "https" else 80)
    if host not in LOOPBACK_HOSTS or request.url.scheme != "http":
        raise HTTPException(
            status_code=422,
            detail=(
                "Continue with ChatGPT needs ÆHub opened on this computer (or through a Tailcat forward): "
                "OpenAI sends the browser back only to 127.0.0.1."
            ),
        )
    url = chatgpt_plan.start(port, origin + RETURN_PATH, principal.id, principal.workspace_id)
    return {"url": url}


@router.delete("", response_model=ChatGPTDisconnected)
async def chatgpt_disconnect(principal: Principal = Depends(resolve_principal)) -> Dict[str, Any]:
    _owner(principal)
    if not chatgpt_plan.signed_in():
        raise HTTPException(status_code=404, detail="The ChatGPT plan is not connected.")
    revoked = await chatgpt_plan.sign_out()
    await asyncio.to_thread(
        _audit, principal.id, principal.workspace_id, "disconnect", {"revoked": revoked}
    )
    return {"disconnected": True, "revoked": revoked}


def _page(message: str) -> HTMLResponse:
    text = html.escape(message)
    return HTMLResponse(
        "<!doctype html><meta charset='utf-8'><title>ÆHub · ChatGPT</title>"
        "<body style='background:#030714;color:#dce6ff;font-family:system-ui;padding:40px'>"
        f"<p>{text}</p><p>Go back to ÆHub → Settings. · Torna su ÆHub → IMPOSTAZIONI.</p></body>",
        status_code=400,
    )


def _back(return_to: str, outcome: str) -> RedirectResponse:
    separator = "&" if "?" in return_to else "?"
    return RedirectResponse(f"{return_to}{separator}chatgpt={outcome}", status_code=303)


@callback_router.get(chatgpt_plan.CALLBACK_PATH, response_model=None, include_in_schema=False)
async def chatgpt_callback(
    state: str = Query(default="", max_length=200),
    code: str = Query(default="", max_length=4000),
    client_id: str = Query(default="", max_length=300),
    error: str = Query(default="", max_length=200),
) -> HTMLResponse | RedirectResponse:
    attempt = chatgpt_plan.flow_of(state)
    if attempt is None:
        return _page("This ChatGPT sign-in has expired or was already used.")
    if error or not code:
        chatgpt_plan.refuse(state)
        return desktop_done("ChatGPT", False) or _back(attempt.return_to, "refused")
    try:
        used = await chatgpt_plan.finish(state, code, client_id or None)
    except chatgpt_plan.SignInFailed as exc:
        return _page(f"The ChatGPT sign-in did not complete: {exc}")
    plan_usage = bool(chatgpt_plan.status()["plan_usage"])
    await asyncio.to_thread(
        _audit, used.owner_id, used.workspace_id, "connect", {"plan_usage": plan_usage}
    )
    return desktop_done("ChatGPT", True) or _back(
        used.return_to, "connected" if plan_usage else "no_plan_usage"
    )


__all__ = ["callback_router", "router"]
