"""
@file backend/app/api/claude_code.py
@description The owner's Claude plan through Claude Code (ADR-100), from SETTINGS.

GET  /api/models/claude-code         installed or not, its version, signed in
                                     with a Claude plan or not, the plan's
                                     windows last reported, the last refusal,
                                     and the sign-in command (`refresh=true`
                                     asks Claude Code again)
POST /api/models/claude-code/login   open a terminal on this computer with
                                     `claude auth login` (owner only)

ÆHub never signs in for the owner and never reads the credentials: the
sign-in is Claude Code's own, typed by the owner in a terminal. The login
command opens a terminal only when this API runs on the owner's computer
(the browser reaches it on 127.0.0.1); elsewhere, or when no terminal is
found, the page shows the command to type.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.shapes import Shape
from app.core.security import Principal, resolve_principal
from app.domain.models.identity import RoleEnum
from app.llm_config import claude_code

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/models/claude-code", tags=["settings"])

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}
# Linux terminals, in order, with the flag that runs a program in them.
LINUX_TERMINALS = (
    ("x-terminal-emulator", "-e"),
    ("gnome-terminal", "--"),
    ("konsole", "-e"),
    ("xfce4-terminal", "-x"),
    ("kitty", ""),
    ("alacritty", "-e"),
    ("xterm", "-e"),
)


class ClaudeCodeCheck(Shape):
    installed: bool
    version: Optional[str]
    signed_in: bool
    auth_method: Optional[str]
    plan: bool
    error: Optional[str]


class ClaudeCodeWindow(Shape):
    name: str
    used_percent: Optional[float]
    window_minutes: Optional[int]
    resets_in_seconds: Optional[int]
    status: str


class ClaudeCodeLimit(Shape):
    kind: str
    code: str
    at: float


class ClaudeCodeStatus(Shape):
    check: ClaudeCodeCheck
    windows: List[ClaudeCodeWindow]
    windows_at: Optional[float]
    limit: Optional[ClaudeCodeLimit]
    usage_page: str
    install_page: str
    login_command: str


class ClaudeCodeLogin(Shape):
    opened: bool
    command: str


def terminal_command(arguments: List[str]) -> Optional[List[str]]:
    """
    The command that opens a terminal running `arguments` on this system, or
    None when no terminal is known. The arguments stay a list: nothing is
    passed through a shell.
    """
    if sys.platform == "darwin":
        line = " ".join(f"'{argument}'" for argument in arguments)
        return [
            "osascript",
            "-e",
            f'tell application "Terminal" to do script "{line}"',
            "-e",
            'tell application "Terminal" to activate',
        ]
    if os.name == "nt":
        return ["cmd.exe", "/c", "start", "Claude Code", "cmd.exe", "/k", *arguments]
    for name, flag in LINUX_TERMINALS:
        found = shutil.which(name)
        if found:
            return [found, *([flag] if flag else []), *arguments]
    return None


@router.get("", response_model=ClaudeCodeStatus)
async def claude_code_status(
    refresh: bool = False, principal: Principal = Depends(resolve_principal)
) -> Dict[str, Any]:
    del principal
    check = await claude_code.check(refresh=refresh)
    return {**claude_code.status(), "check": check, "login_command": claude_code.login_command()}


@router.post("/login", response_model=ClaudeCodeLogin)
async def claude_code_login(
    request: Request, principal: Principal = Depends(resolve_principal)
) -> Dict[str, Any]:
    if principal.role != RoleEnum.ADMIN:
        raise HTTPException(status_code=403, detail="Only the owner can sign Claude Code in.")
    path = claude_code.cli_path()
    if path is None:
        raise HTTPException(status_code=404, detail="Claude Code is not installed.")
    command = claude_code.login_command()
    # A terminal opens on the computer this API runs on: only when it is the owner's.
    host = (request.url.hostname or "").lower()
    terminal = (
        terminal_command([path, *claude_code.LOGIN_COMMAND.split(" ")])
        if host in LOOPBACK_HOSTS
        else None
    )
    if terminal is None:
        return {"opened": False, "command": command}
    try:
        subprocess.Popen(  # noqa: S603 - a fixed program list, no shell
            terminal,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=claude_code.environment(),
            start_new_session=os.name != "nt",
        )
    except OSError as exc:
        logger.warning("No terminal opened for Claude Code's sign-in: %s", type(exc).__name__)
        return {"opened": False, "command": command}
    # The next status asks Claude Code again.
    claude_code.forget_status()
    return {"opened": True, "command": command}


__all__ = ["router", "terminal_command"]
