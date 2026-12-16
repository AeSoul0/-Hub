"""
@file backend/app/api/vibe.py
@description The owner's Mistral plan through the Vibe program (ADR-101),
from SETTINGS.

GET  /api/models/vibe         installed or not, its version, with a key to
                              answer with or not, the last refusal, and the
                              sign-in command (`refresh=true` asks Vibe
                              again)
POST /api/models/vibe/login   open a terminal on this computer with
                              `vibe --setup` (owner only)

ÆHub never signs in for the owner and never reads the credentials: the
sign-in is Vibe's own, typed by the owner in a terminal. The login command
opens a terminal only when this API runs on the owner's computer (the
browser reaches it on 127.0.0.1); elsewhere, or when no terminal is found,
the page shows the command to type.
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
from app.llm_config import vibe

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/models/vibe", tags=["settings"])


class VibeCheck(Shape):
    installed: bool
    version: Optional[str]
    signed_in: bool
    error: Optional[str]


class VibeLimit(Shape):
    kind: str
    code: str
    at: float


class VibeStatus(Shape):
    check: VibeCheck
    windows: List[Any]
    windows_at: Optional[float]
    limit: Optional[VibeLimit]
    usage_page: str
    install_page: str
    login_command: str


class VibeLogin(Shape):
    opened: bool
    command: str


@router.get("", response_model=VibeStatus)
async def vibe_status(
    refresh: bool = False, principal: Principal = Depends(resolve_principal)
) -> Dict[str, Any]:
    del principal
    check = await vibe.check(refresh=refresh)
    return {**vibe.status(), "check": check, "login_command": vibe.login_command()}


@router.post("/login", response_model=VibeLogin)
async def vibe_login(
    request: Request, principal: Principal = Depends(resolve_principal)
) -> Dict[str, Any]:
    if principal.role != RoleEnum.ADMIN:
        raise HTTPException(status_code=403, detail="Only the owner can sign Vibe in.")
    path = vibe.cli_path()
    if path is None:
        raise HTTPException(status_code=404, detail="Vibe is not installed.")
    command = vibe.login_command()
    # A terminal opens on the computer this API runs on: only when it is the owner's.
    host = (request.url.hostname or "").lower()
    terminal = (
        terminal_command([path, *vibe.LOGIN_COMMAND.split(" ")]) if host in LOOPBACK_HOSTS else None
    )
    if terminal is None:
        return {"opened": False, "command": command}
    try:
        subprocess.Popen(  # noqa: S603 - a fixed program list, no shell
            terminal,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=vibe.environment(),
            start_new_session=os.name != "nt",
        )
    except OSError as exc:
        logger.warning("No terminal opened for Vibe's sign-in: %s", type(exc).__name__)
        return {"opened": False, "command": command}
    # The next status asks Vibe again.
    vibe.forget_status()
    return {"opened": True, "command": command}


__all__ = ["router"]
