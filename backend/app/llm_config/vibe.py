"""
@file backend/app/llm_config/vibe.py
@description The owner's Mistral plan through the Vibe program (ADR-101), the
way ADR-100 takes the Claude plan through Claude Code: the program the owner
installed and signed in is run as published, and ÆHub never touches the
sign-in.

- **The program**: the `vibe` the owner installed (AEHUB_VIBE_PATH, else the
  one on PATH or in an installer's folder). ÆHub ships no copy.
- **The sign-in**: `vibe --setup`, run by the owner in a terminal (SETTINGS
  can open one with the command). Vibe keeps its key where it keeps it (its
  own configuration, or the environment variable its configuration names,
  MISTRAL_API_KEY by default); ÆHub only reads whether a key seems to be
  there, never its value.
- **The requests**: each model turn of a run is one `vibe -p` in
  programmatic mode with no tool (adapters/vibe.py). A Mistral key on a Pro
  plan uses the plan's included API allowance (ADR-100).
- **No windows**: unlike Claude Code, Vibe's programmatic output reports no
  rate-limit window, so SETTINGS shows the last refusal only.
- **No price**: the turns cost the plan, not tokens (`vibe:` models,
  pricing.price_for).
"""

from __future__ import annotations

import asyncio
import os
import shutil
import threading
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

PROVIDER = "vibe"
PATH_SETTING = "AEHUB_VIBE_PATH"
INSTALL_PAGE = "https://docs.mistral.ai/vibe"
USAGE_PAGE = "https://console.mistral.ai/usage"
LOGIN_COMMAND = "--setup"
# The default variable Vibe reads its key from (its configuration may name
# another one; this is only what "seems signed in" means for SETTINGS).
KEY_VARIABLE = "MISTRAL_API_KEY"
STATUS_SECONDS = 15.0
STATUS_CACHE_SECONDS = 30.0


class NotAvailable(RuntimeError):
    """Vibe is not installed, or has no key to answer with."""


def install_dirs() -> List[str]:
    """
    Where Vibe's installer and pip put `vibe`, for an app opened from the
    Dock, the Start menu or a launcher, whose PATH lacks the user's shell
    additions.
    """
    home = os.path.expanduser("~")
    if os.name == "nt":
        profile = os.environ.get("USERPROFILE") or home
        return [
            os.path.join(profile, ".local", "bin"),
            os.path.join(home, "AppData", "Roaming", "Python", "Scripts"),
        ]
    return [os.path.join(home, ".local", "bin"), "/usr/local/bin"]


def cli_path() -> Optional[str]:
    """
    The Vibe program: AEHUB_VIBE_PATH, else `vibe` on PATH, else in the
    installers' folders. The path is read from the environment only, never
    from SETTINGS, so no saved setting can name a program to run.
    """
    configured = (os.environ.get(PATH_SETTING) or "").strip()
    if configured:
        return configured if os.path.isfile(configured) else None
    found = shutil.which("vibe")
    if found:
        return found
    names = ("vibe.exe", "vibe.cmd") if os.name == "nt" else ("vibe",)
    for folder in install_dirs():
        for name in names:
            candidate = os.path.join(folder, name)
            if os.path.isfile(candidate) and (os.name == "nt" or os.access(candidate, os.X_OK)):
                return candidate
    return None


def environment() -> Dict[str, str]:
    """
    The environment of a Vibe process: the user's, as it is. Unlike Claude
    Code, Vibe's sign-in may live in an environment variable (MISTRAL_API_KEY
    by default): dropping it would cut the plan off, not protect it.
    """
    return dict(os.environ)


def configured_key() -> bool:
    """
    Whether a key seems to be there, without reading it: the default
    variable is set, or Vibe's own configuration exists (it may name
    another variable, or hold the provider itself).
    """
    if (os.getenv(KEY_VARIABLE) or "").strip():
        return True
    home = os.path.expanduser("~")
    return os.path.isfile(os.path.join(home, ".vibe", "config.toml"))


@dataclass
class _State:
    checked: float = 0.0
    status: Optional[Dict[str, Any]] = None
    limit: Optional[Dict[str, Any]] = None


_state = _State()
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
    Whether Vibe can answer: installed (its version) and with a key to
    answer with, as far as can be known without reading one. Cached
    STATUS_CACHE_SECONDS.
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
        "error": None,
    }
    if path is not None:
        try:
            code, version = await _run(path, "--version")
            status["installed"] = code == 0
            status["version"] = version.strip().split(" ")[0][:40] or None
            status["signed_in"] = status["installed"] and configured_key()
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
    Vibe missing, or known to have no key (ADR-101), as the configuration
    check's (code, message, values). Whether a key is there comes from the
    last check: a check runs a program, so the configuration check never
    waits for one, and an unknown sign-in is no problem.
    """
    used_by = ", ".join(roles)
    if cli_path() is None:
        return (
            "vibe_missing",
            f"Vibe is used by {used_by}, but the vibe program is not found: install it "
            f"({INSTALL_PAGE}) or set {PATH_SETTING}.",
            {"roles": used_by},
        )
    status = cached_status()
    if status is not None and status["installed"] and not status["signed_in"]:
        return (
            "vibe_signed_out",
            f"Vibe is used by {used_by}, but it has no key to answer with: "
            "SETTINGS → Models → Vibe.",
            {"roles": used_by},
        )
    return None


def note_failure(kind: str, code: str) -> None:
    """A turn refused: the plan's limit, no key, or an error of Vibe."""
    with _lock:
        _state.limit = {"kind": kind, "code": code[:80], "at": time.time()}
        if kind in ("signed_out", "not_installed"):
            _state.status = None


def note_success() -> None:
    with _lock:
        _state.limit = None


def status() -> Dict[str, Any]:
    """What SETTINGS shows of the plan: the last check and the last refusal."""
    with _lock:
        checked = dict(_state.status) if _state.status is not None else None
        limit = dict(_state.limit) if _state.limit else None
    return {
        "check": checked,
        "windows": [],
        "windows_at": None,
        "limit": limit,
        "usage_page": USAGE_PAGE,
        "install_page": INSTALL_PAGE,
    }


def login_command() -> str:
    """The command that signs Vibe in, as the owner types it in a terminal."""
    path = cli_path() or "vibe"
    quoted = f'"{path}"' if " " in path else path
    return f"{quoted} {LOGIN_COMMAND}"


def reset_for_tests() -> None:
    with _lock:
        _state.status, _state.checked, _state.limit = None, 0.0, None


__all__ = [
    "INSTALL_PAGE",
    "KEY_VARIABLE",
    "LOGIN_COMMAND",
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
    "note_success",
    "reset_for_tests",
    "status",
]
