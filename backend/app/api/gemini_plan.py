"""
@file backend/app/api/gemini_plan.py
@description The owner's Gemini plan through the Antigravity CLI (ADR-102),
from SETTINGS.

GET  /api/models/gemini-plan         installed or not, its version, with a
                                     sign-in cached or not, the plan's quota
                                     windows, the last refusal, and how to
                                     sign in (`refresh=true` asks the program
                                     again)
POST /api/models/gemini-plan/login   open a terminal on this computer with an
                                     interactive `agy` session (owner only)

ÆHub never signs in for the owner and never reads the credentials: the
sign-in is Google's own, cached by the program when the owner signs in
inside its interactive session. The login command opens a terminal only when
this API runs on the owner's computer (the browser reaches it on 127.0.0.1);
elsewhere, or when no terminal is found, the page shows the command to type.
"""

from __future__ import annotations

import logging
import os
import subprocess
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.claude_code import LOOPBACK_HOSTS, terminal_command
from app.api.shapes import Shape
from app.core.security import Principal, resolve_principal
from app.domain.models.identity import RoleEnum
from app.llm_config import gemini_plan

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/models/gemini-plan", tags=["settings"])


class GeminiPlanCheck(Shape):
    installed: bool
    version: Optional[str]
    signed_in: Optional[bool]
    error: Optional[str]


class GeminiPlanWindow(Shape):
    name: str
    used_percent: float
    window_minutes: Optional[int]
    resets_in_seconds: Optional[float]


class GeminiPlanLimit(Shape):
    kind: str
    code: str
    at: float


class GeminiPlanStatus(Shape):
    check: GeminiPlanCheck
    windows: List[GeminiPlanWindow]
    windows_at: Optional[float]
    limit: Optional[GeminiPlanLimit]
    usage_page: str
    install_page: str
    login_command: str


class GeminiPlanLogin(Shape):
    opened: bool
    command: str


@router.get("", response_model=GeminiPlanStatus)
async def gemini_plan_status(
    refresh: bool = False, principal: Principal = Depends(resolve_principal)
) -> Dict[str, Any]:
    del principal
    check = await gemini_plan.check(refresh=refresh)
    return {**gemini_plan.status(), "check": check, "login_command": gemini_plan.login_command()}


@router.post("/login", response_model=GeminiPlanLogin)
async def gemini_plan_login(
    request: Request, principal: Principal = Depends(resolve_principal)
) -> Dict[str, Any]:
    if principal.role != RoleEnum.ADMIN:
        raise HTTPException(status_code=403, detail="Only the owner can sign the Gemini plan in.")
    path = gemini_plan.cli_path()
    if path is None:
        raise HTTPException(status_code=404, detail="The Antigravity CLI is not installed.")
    command = gemini_plan.login_command()
    # A terminal opens on the computer this API runs on: only when it is the owner's.
    host = (request.url.hostname or "").lower()
    terminal = terminal_command([path]) if host in LOOPBACK_HOSTS else None
    if terminal is None:
        return {"opened": False, "command": command}
    try:
        subprocess.Popen(  # noqa: S603 - a fixed program list, no shell
            terminal,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=gemini_plan.environment(),
            start_new_session=os.name != "nt",
        )
    except OSError as exc:
        logger.warning("No terminal opened for the Gemini plan's sign-in: %s", type(exc).__name__)
        return {"opened": False, "command": command}
    # The next status asks the program again.
    gemini_plan.forget_status()
    return {"opened": True, "command": command}


__all__ = ["router"]
