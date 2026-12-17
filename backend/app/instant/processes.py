"""
@file backend/app/instant/processes.py
@description Finds the running processes of an app and closes them (ADR-116, "close").

"chiudi Spotify" closes Spotify the way its own window would: on Windows
taskkill without /F (the app gets WM_CLOSE and may ask to save), elsewhere
SIGTERM. Only a forced close (HIGH risk, approval card) kills.

What may be closed:
- a process whose program name is the app's name ("Spotify.exe", "spotify")
  or the program the owner listed for it in AEHUB_APPS;
- only the current user's own processes;
- never ÆHub itself, the process that started it, nor the system's own
  shell, session, audio and services (explorer, gnome-shell, systemd, ...),
  whatever the app is called.
"""

from __future__ import annotations

import os
import re
import subprocess  # nosec B404 - taskkill with a fixed argument list
import sys
import unicodedata
from pathlib import Path
from typing import Iterable, List, Optional, Set, Tuple

import psutil

# Never closed, whatever name is asked: the system, the session and ÆHub's own engine.
# fmt: off
PROTECTED = frozenset(
    {
        # Windows
        "explorer", "dwm", "csrss", "winlogon", "wininit", "lsass", "services", "svchost", "smss", "sihost",
        "fontdrvhost", "ctfmon", "taskhostw", "runtimebroker", "searchhost", "startmenuexperiencehost",
        "shellexperiencehost", "textinputhost", "conhost", "system", "registry",
        # Linux and macOS
        "systemd", "init", "launchd", "loginwindow", "windowserver", "dock", "finder", "gnomeshell", "plasmashell",
        "kwin", "kwinx11", "kwinwayland", "xorg", "xwayland", "gdm", "sddm", "dbusdaemon", "dbusbroker",
        "pipewire", "pipewirepulse", "wireplumber", "pulseaudio", "polkitd", "sshd", "sudo", "su",
        # ÆHub's engine and what it runs on
        "aehub", "python", "pythonw", "python3", "postgres", "redisserver", "uvicorn",
    }
)
# fmt: on


class CloseError(RuntimeError):
    """The app could not be closed."""


def key(name: str) -> str:
    """A name as compared: lowercase, no accents, no extension, letters and digits only."""
    stem = Path(name).stem if Path(name).suffix.lower() in {".exe", ".app", ".bin", ".appimage"} else name
    text = unicodedata.normalize("NFKD", stem.lower())
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", "", text)


def _protected_pids() -> Set[int]:
    """ÆHub's own process and every process above it (the launcher, the desktop app)."""
    pids = {os.getpid()}
    try:
        pids.update(parent.pid for parent in psutil.Process().parents())
    except psutil.Error:
        pass
    return pids


def _current_user() -> Optional[str]:
    try:
        return psutil.Process().username()
    except psutil.Error:
        return None


def find(names: Iterable[str]) -> List[psutil.Process]:
    """The current user's running processes whose program is one of these names; never a protected one."""
    wanted = {key(name) for name in names if key(name)} - PROTECTED
    if not wanted:
        return []
    user, protected = _current_user(), _protected_pids()
    found: List[psutil.Process] = []
    for process in psutil.process_iter(["pid", "name", "username"]):
        info = process.info
        program = key(str(info.get("name") or ""))
        if program not in wanted or program in PROTECTED or info.get("pid") in protected:
            continue
        if user is not None and info.get("username") != user:
            continue
        found.append(process)
    return found


_LAUNCHERS = frozenset({"env", "sh", "bash", "flatpak", "snap", "gio", "gtklaunch", "xdgopen", "cmd", "start"})


def _exec_program(entry: Path) -> Optional[str]:
    """The program a .desktop entry's Exec line starts ("/usr/bin/gimp-2.10 %U" -> "gimp-2.10")."""
    try:
        lines = entry.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    for line in lines:
        if line.startswith("Exec="):
            words = line[len("Exec=") :].split()
            program = Path(words[0]).name if words else ""
            return program if program and key(program) not in _LAUNCHERS else None
    return None


def names_for(phrase: str) -> Tuple[str, List[str]]:
    """
    (the app's name to show, the program names its processes may have) for
    the words the owner said: the words themselves, the app in AEHUB_APPS,
    the app in the system's menus and the program its menu entry starts.
    """
    from app.instant import installed_apps
    from app.instant.apps import configured_apps

    shown, names = phrase.strip(), [phrase.strip()]
    command = configured_apps().get(phrase.strip().lower())
    if command:
        names.append(Path(command[0]).name)
    found = installed_apps.find(phrase)
    if found is not None:
        shown = found.name
        names.append(found.name)
        if found.target.endswith(".desktop"):
            program = _exec_program(Path(found.target))
            if program:
                names.append(program)
    return shown, names


def close(processes: List[psutil.Process], force: bool = False) -> int:
    """Close these processes; how many were asked to. Raises CloseError when none could be."""
    asked = 0
    for process in processes:
        try:
            if force:
                process.kill()
            elif sys.platform == "win32":
                # No /F: the app gets WM_CLOSE, like its window's X, and may ask to save.
                done = subprocess.run(  # nosec B603 B607 - fixed argument list, a pid
                    ["taskkill", "/PID", str(process.pid)], capture_output=True, timeout=10, check=False
                )
                if done.returncode != 0:
                    continue
            else:
                process.terminate()
            asked += 1
        except (psutil.Error, OSError, subprocess.SubprocessError):
            continue
    if processes and not asked:
        raise CloseError("The app did not let itself be closed: it may belong to another user or to the system.")
    return asked


__all__ = ["PROTECTED", "CloseError", "close", "find", "key", "names_for"]
