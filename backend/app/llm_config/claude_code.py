"""
@file backend/app/llm_config/claude_code.py
@description The owner's Claude plan through Claude Code (ADR-100).

Anthropic lets a person sign in to the unmodified Claude Code program with
their own Claude plan, and forbids apps to offer the Claude.ai login, to
read or keep its credentials, or to send requests with them
(https://code.claude.com/docs/en/legal-and-compliance). So ÆHub, like T3
Code, never touches the sign-in:

- **The program**: the `claude` the owner installed (AEHUB_CLAUDE_CODE_PATH,
  else the one on PATH or in its installer's folder), run as published.
  ÆHub ships no copy.
- **The sign-in**: `claude auth login`, run by the owner in a terminal
  (SETTINGS can open one with the command). ÆHub only asks
  `claude auth status`, whose answer holds no secret, and keeps only
  whether it is signed in and how.
- **The requests**: each model turn of a run is one `claude -p` with no
  built-in tool (adapters/claude_code.py). ÆHub's API key for the
  `anthropic` provider is never passed to it, so the turn uses the plan.
- **The limits**: Claude Code reports the plan's windows (five hours, week)
  in its output when they change (`rate_limit_event`). The last ones seen
  are kept here for SETTINGS; until then they are "not available".
- **No price**: the turns cost the plan, not tokens (`claude_code:` models,
  pricing.price_for).
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
import threading
import time
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple

PROVIDER = "claude_code"
PATH_SETTING = "AEHUB_CLAUDE_CODE_PATH"
INSTALL_PAGE = "https://code.claude.com/docs/en/setup"
USAGE_PAGE = "https://claude.ai/settings/usage"
LOGIN_COMMAND = "auth login --claudeai"
STATUS_SECONDS = 15.0
STATUS_CACHE_SECONDS = 30.0
# Variables that would make Claude Code bill an API key instead of the plan.
API_KEY_VARIABLES = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
HOST_SESSION_VARIABLES = (
    "CLAUDECODE",
    "CLAUDE_CODE_SESSION_ID",
    "CLAUDE_CODE_HOST_SESSION_ID",
    "CLAUDE_CODE_CHILD_SESSION",
    "CLAUDE_CODE_SESSION_ATTENDED",
    "CLAUDE_CODE_MESSAGING_SOCKET",
    "CLAUDE_CODE_MESSAGING_TOKEN",
    "CLAUDE_CODE_EXECPATH",
    "CLAUDE_CODE_DESKTOP_APP_VERSION",
    "CLAUDE_EFFORT",
    "CLAUDE_PID",
    "CLAUDE_AGENT_SDK_VERSION",
)
# The windows Claude Code reports, by its names.
WINDOW_MINUTES = {
    "five_hour": 300,
    "seven_day": 7 * 24 * 60,
    "seven_day_opus": 7 * 24 * 60,
    "seven_day_sonnet": 7 * 24 * 60,
}


class NotAvailable(RuntimeError):
    """Claude Code is not installed, or not signed in with a Claude plan."""


def install_dirs() -> List[str]:
    """
    Where Claude Code's own installer and npm put `claude`, for an app opened
    from the Dock, the Start menu or a launcher, whose PATH lacks the user's
    shell additions. Adapted from T3 Code (MIT, Copyright (c) 2026 T3 Tools
    Inc.): packages/shared/src/vendorCliInstall.ts and
    listExistingPosixCliDirs in packages/shared/src/shell.ts.
    """
    home = os.path.expanduser("~")
    if os.name == "nt":
        profile = os.environ.get("USERPROFILE") or home
        dirs = [os.path.join(profile, ".local", "bin")]
        if os.environ.get("APPDATA"):
            dirs.append(os.path.join(os.environ["APPDATA"], "npm"))
        return dirs
    brew = "/opt/homebrew/bin" if sys.platform == "darwin" else "/home/linuxbrew/.linuxbrew/bin"
    return [
        os.path.join(home, ".local", "bin"),
        os.path.join(home, ".claude", "local"),
        brew,
        "/usr/local/bin",
    ]


def cli_path() -> Optional[str]:
    """
    The Claude Code program: AEHUB_CLAUDE_CODE_PATH, else `claude` on PATH,
    else in the installers' folders. The path is read from the environment
    only, never from SETTINGS, so no saved setting can name a program to run.
    """
    configured = (os.environ.get(PATH_SETTING) or "").strip()
    if configured:
        return configured if os.path.isfile(configured) else None
    found = shutil.which("claude")
    if found:
        return found
    names = ("claude.exe", "claude.cmd") if os.name == "nt" else ("claude",)
    for folder in install_dirs():
        for name in names:
            candidate = os.path.join(folder, name)
            if os.path.isfile(candidate) and (os.name == "nt" or os.access(candidate, os.X_OK)):
                return candidate
    return None


def environment() -> Dict[str, str]:
    """
    The environment of a Claude Code process: the user's, without ÆHub's API
    keys and without the variables of a Claude Code session that may have
    started ÆHub (a `claude` run with them acts as part of that session).
    The list and the entrypoint follow T3 Code (MIT, Copyright (c) 2026 T3
    Tools Inc.), apps/server/src/provider/Drivers/ClaudeHome.ts.
    """
    dropped = set(API_KEY_VARIABLES) | set(HOST_SESSION_VARIABLES)
    env = {name: value for name, value in os.environ.items() if name not in dropped}
    env["CLAUDE_CODE_ENTRYPOINT"] = "aehub"
    # No prompt for updates or telemetry questions in the middle of a turn.
    env.setdefault("DISABLE_AUTOUPDATER", "1")
    return env


@dataclass
class Window:
    name: str
    used_percent: Optional[float]
    window_minutes: Optional[int]
    resets_in_seconds: Optional[int]
    status: str


@dataclass
class _State:
    checked: float = 0.0
    status: Optional[Dict[str, Any]] = None
    windows: Dict[str, Dict[str, Any]] = None  # type: ignore[assignment]
    windows_at: Optional[float] = None
    limit: Optional[Dict[str, Any]] = None


_state = _State(windows={})
_lock = threading.Lock()


async def _run(path: str, *args: str) -> tuple[int, str]:
    process = await asyncio.create_subprocess_exec(
        path,
        *args,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        env=environment(),
    )
    try:
        out, _ = await asyncio.wait_for(process.communicate(), STATUS_SECONDS)
    except asyncio.TimeoutError:
        process.kill()
        await process.wait()
        raise
    return process.returncode or 0, out.decode("utf-8", "replace")


async def check(refresh: bool = False) -> Dict[str, Any]:
    """
    Whether Claude Code can answer: installed (its version), signed in, and
    with what (a Claude plan or another method). Cached STATUS_CACHE_SECONDS.
    """
    with _lock:
        if (
            not refresh
            and _state.status is not None
            and time.monotonic() - _state.checked < STATUS_CACHE_SECONDS
        ):
            return dict(_state.status)

    path = cli_path()
    status: Dict[str, Any] = {
        "installed": False,
        "version": None,
        "signed_in": False,
        "auth_method": None,
        "plan": False,
        "error": None,
    }
    if path is not None:
        try:
            code, version = await _run(path, "--version")
            status["installed"] = code == 0
            status["version"] = version.strip().split(" ")[0][:40] or None
            if status["installed"]:
                _, answer = await _run(path, "auth", "status", "--json")
                auth = json.loads(answer or "{}")
                status["signed_in"] = bool(auth.get("loggedIn"))
                method = str(auth.get("authMethod") or "none")[:40]
                status["auth_method"] = method
                # A Claude plan signs in through claude.ai; a Console key or
                # a cloud provider is billed per token instead.
                per_token = any(
                    word in method.lower()
                    for word in ("key", "console", "bedrock", "vertex", "foundry")
                )
                status["plan"] = status["signed_in"] and not per_token
        except (OSError, ValueError, asyncio.TimeoutError) as exc:
            status["error"] = type(exc).__name__
    with _lock:
        _state.status, _state.checked = status, time.monotonic()
    return dict(status)


def cached_status() -> Optional[Dict[str, Any]]:
    with _lock:
        return dict(_state.status) if _state.status is not None else None


def forget_status() -> None:
    with _lock:
        _state.status = None


def config_issue(roles: List[str]) -> Optional[Tuple[str, str, Dict[str, str]]]:
    """
    Claude Code missing, or known to be signed out (ADR-100), as the
    configuration check's (code, message, values). Whether it is signed in
    comes from its last check: a check runs a program, so the configuration
    check never waits for one, and an unknown sign-in is no problem.
    """
    used_by = ", ".join(roles)
    if cli_path() is None:
        return (
            "claude_code_missing",
            f"Claude Code is used by {used_by}, but the claude program is not found: install it "
            f"({INSTALL_PAGE}) or set {PATH_SETTING}.",
            {"roles": used_by},
        )
    status = cached_status()
    if status is not None and status["installed"] and not status["plan"]:
        return (
            "claude_code_signed_out",
            f"Claude Code is used by {used_by}, but it is not signed in with a Claude plan: "
            "SETTINGS → Models → Claude Code.",
            {"roles": used_by},
        )
    return None


def note_rate_limit(info: Dict[str, Any]) -> None:
    """One `rate_limit_event` of Claude Code: the plan's window as it is now."""
    name = str(info.get("rateLimitType") or "")
    if name not in WINDOW_MINUTES:
        return
    used = info.get("utilization")
    resets = info.get("resetsAt")
    with _lock:
        _state.windows[name] = {
            "status": str(info.get("status") or "allowed")[:20],
            "used_percent": round(float(used) * 100, 1) if isinstance(used, (int, float)) else None,
            "resets_at": float(resets) if isinstance(resets, (int, float)) else None,
        }
        _state.windows_at = time.time()
        if info.get("status") == "rejected":
            _state.limit = {"kind": "limit", "code": name, "at": time.time()}


def note_failure(kind: str, code: str) -> None:
    """A turn refused: the plan's limit, signed out, or an error of Claude Code."""
    with _lock:
        _state.limit = {"kind": kind, "code": code[:80], "at": time.time()}
        if kind == "signed_out":
            _state.status = None


def note_success() -> None:
    with _lock:
        _state.limit = None


def windows() -> List[Window]:
    """The plan's windows last reported, with the time left to their reset."""
    now = time.time()
    with _lock:
        seen = dict(_state.windows)
    return [
        Window(
            name=name,
            used_percent=window["used_percent"],
            window_minutes=WINDOW_MINUTES[name],
            resets_in_seconds=max(0, int(window["resets_at"] - now))
            if window["resets_at"]
            else None,
            status=window["status"],
        )
        for name, window in sorted(seen.items())
    ]


def status() -> Dict[str, Any]:
    """What SETTINGS shows of the plan: the last check, the windows, the last refusal."""
    with _lock:
        checked = dict(_state.status) if _state.status is not None else None
        limit = dict(_state.limit) if _state.limit else None
        windows_at = _state.windows_at
    return {
        "check": checked,
        "windows": [asdict(window) for window in windows()],
        "windows_at": windows_at,
        "limit": limit,
        "usage_page": USAGE_PAGE,
        "install_page": INSTALL_PAGE,
    }


def login_command() -> str:
    """The command that signs Claude Code in, as the owner types it in a terminal."""
    path = cli_path() or "claude"
    quoted = f'"{path}"' if " " in path else path
    return f"{quoted} {LOGIN_COMMAND}"


def reset_for_tests() -> None:
    with _lock:
        _state.status, _state.checked, _state.windows, _state.windows_at, _state.limit = (
            None,
            0.0,
            {},
            None,
            None,
        )


__all__ = [
    "INSTALL_PAGE",
    "NotAvailable",
    "PATH_SETTING",
    "PROVIDER",
    "USAGE_PAGE",
    "check",
    "cached_status",
    "cli_path",
    "config_issue",
    "environment",
    "forget_status",
    "install_dirs",
    "login_command",
    "note_failure",
    "note_rate_limit",
    "note_success",
    "status",
    "windows",
]
