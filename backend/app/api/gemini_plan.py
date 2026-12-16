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
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Request

from app.api.plan_login import plan_status, sign_in
from app.api.shapes import Shape
from app.core.security import Principal, resolve_principal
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
    return await plan_status(gemini_plan, refresh)


@router.post("/login", response_model=GeminiPlanLogin)
async def gemini_plan_login(
    request: Request, principal: Principal = Depends(resolve_principal)
) -> Dict[str, Any]:
    return sign_in(
        request,
        principal,
        gemini_plan,
        arguments=gemini_plan.LOGIN_COMMAND,
        label="the Gemini plan",
        forbidden="Only the owner can sign the Gemini plan in.",
        missing="The Antigravity CLI is not installed.",
        logger=logger,
    )


__all__ = ["router"]
