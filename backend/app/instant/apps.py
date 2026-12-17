"""
@file backend/app/instant/apps.py
@description The apps and folders the user lets ÆHub open, and how they are opened (V1, ADR-035).

AEHUB_APPS is a JSON object chosen by the owner in Settings: a name the user
says ("spotify") -> what to start, either a path or command ("C:/.../Spotify.exe",
"firefox") or a list of program and arguments (["code", "--new-window"]).
Nothing else can be started: there is no shell and no free command line.

Programs start detached, with no console window: on Windows DETACHED_PROCESS,
elsewhere a new session with the output thrown away. A link, a document or a
URI scheme ("spotify:") is handed to the system's opener.

Opening an app works only when the backend runs on the user's computer (the
desktop app or a local backend). Inside a container it would start the
program in the container, so the tools are not offered there.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.runtime_config import config_value

APPS_SETTING = "AEHUB_APPS"
NAME = re.compile(r"^[^\W_][\w .'+-]{0,39}$")
MAX_APPS = 50

# Folders that can be opened by name, in Italian and in English.
FOLDERS: Dict[str, str] = {
    "download": "Downloads",
    "downloads": "Downloads",
    "scaricati": "Downloads",
    "documenti": "Documents",
    "documents": "Documents",
    "scrivania": "Desktop",
    "desktop": "Desktop",
    "immagini": "Pictures",
    "foto": "Pictures",
    "pictures": "Pictures",
    "photos": "Pictures",
    "musica": "Music",
    "music": "Music",
    "video": "Videos",
    "videos": "Videos",
}


class AppConfigError(ValueError):
    """AEHUB_APPS is not a valid list of apps."""


class LaunchError(RuntimeError):
    """The app or folder could not be opened."""


def parse_apps(raw: str) -> Dict[str, List[str]]:
    """
    Read AEHUB_APPS: name -> program and arguments. Names are matched without
    case. Raises AppConfigError with a message for the Settings page.
    """
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AppConfigError(f"The app list is not valid JSON: {exc.msg}.") from exc
    if not isinstance(data, dict):
        raise AppConfigError('The app list must be a JSON object, e.g. {"spotify": "spotify"}.')
    if len(data) > MAX_APPS:
        raise AppConfigError(f"At most {MAX_APPS} apps.")

    apps: Dict[str, List[str]] = {}
    for name, target in data.items():
        key = str(name).strip().lower()
        if not NAME.fullmatch(key):
            raise AppConfigError(f"'{name}' is not a valid app name (letters, digits, spaces; at most 40).")
        if isinstance(target, str):
            command = [target.strip()]
        elif isinstance(target, list) and target and all(isinstance(part, str) for part in target):
            command = [part for part in target]
        else:
            raise AppConfigError(f"'{name}': give a path or command, or a list of program and arguments.")
        if not command[0].strip():
            raise AppConfigError(f"'{name}': the program is empty.")
        if key in apps:
            raise AppConfigError(f"'{name}' is listed twice.")
        apps[key] = command
    return apps


def configured_apps() -> Dict[str, List[str]]:
    """The apps in the current settings; an invalid list counts as none."""
    try:
        return parse_apps(config_value(APPS_SETTING) or "")
    except AppConfigError:
        return {}


def in_container() -> bool:
    """Whether the backend runs inside a container, where host apps are out of reach."""
    if os.environ.get("AEHUB_IN_CONTAINER") == "1":
        return True
    return Path("/.dockerenv").exists() or Path("/run/.containerenv").exists()


def _opener() -> Optional[List[str]]:
    """The command that opens a link, a document or a folder with its default app."""
    if sys.platform == "darwin":
        return ["open"]
    opener = shutil.which("xdg-open")
    return [opener] if opener else None


def _detached(command: List[str]) -> None:
    """Start a program and return at once, with no console window and no output kept."""
    options: Dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if sys.platform == "win32":
        options["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        options["start_new_session"] = True
    # A list and no shell: the configured program runs with exactly its
    # arguments, nothing the user says is interpreted.
    process = subprocess.Popen(command, **options)  # noqa: S603 - program from the owner's own app list
    # Reaped when the app closes, whenever that is: no zombie process is left
    # behind on Linux and macOS (Z10).
    threading.Thread(target=process.wait, name="aehub-app-reaper", daemon=True).start()


def _is_document_or_uri(target: str) -> bool:
    if re.match(r"^[a-z][a-z0-9+.-]*:(?![\\/])", target, re.IGNORECASE):
        return True  # "spotify:", "ms-settings:", "https://..."; not "C:\\..."
    return Path(target).suffix.lower() in {".lnk", ".url", ".desktop", ".app"}


def launch_desktop_entry(entry: Path) -> None:
    """
    Start the app a Linux .desktop entry describes. xdg-open would open the
    entry itself, as a text file; gio (or gtk-launch) runs its Exec line.
    """
    gio = shutil.which("gio")
    if gio:
        _detached([gio, "launch", str(entry)])
        return
    gtk = shutil.which("gtk-launch")
    if gtk:
        _detached([gtk, entry.stem])
        return
    raise LaunchError("Neither gio nor gtk-launch is installed: apps from the menu cannot be opened here.")


def launch(command: List[str]) -> None:
    """Open one configured app. Raises LaunchError when it cannot start."""
    if in_container():
        raise LaunchError("ÆHub runs in a container here: it can open apps only when it runs on your computer.")
    program = command[0]
    try:
        if len(command) == 1 and sys.platform != "win32" and Path(program).suffix.lower() == ".desktop":
            if not Path(program).is_file():
                raise LaunchError(f"'{program}' was not found on this computer.")
            launch_desktop_entry(Path(program))
            return
        if len(command) == 1 and _is_document_or_uri(program):
            if sys.platform == "win32":
                os.startfile(program)  # type: ignore[attr-defined]  # noqa: S606 - owner's own app list
                return
            opener = _opener()
            if opener is None:
                raise LaunchError("No program here opens links or documents.")
            _detached(opener + [program])
            return
        if shutil.which(program) is None and not Path(program).exists():
            raise LaunchError(f"'{program}' was not found on this computer.")
        _detached(command)
    except OSError as exc:
        raise LaunchError(f"'{program}' could not start: {exc.strerror or exc}.") from exc


# Windows known folders (KNOWNFOLDERID): where Explorer really keeps them, OneDrive included.
_KNOWN_FOLDERS = {
    "Downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
    "Documents": "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}",
    "Desktop": "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}",
    "Pictures": "{33E28130-4E1E-4676-835A-98395C3BC3BB}",
    "Music": "{4BD8D571-6D19-48D3-BE97-422220080E43}",
    "Videos": "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}",
}
# Linux user directories (xdg-user-dirs): "Scaricati" on an Italian Fedora.
_XDG_NAMES = {
    "Downloads": "XDG_DOWNLOAD_DIR",
    "Documents": "XDG_DOCUMENTS_DIR",
    "Desktop": "XDG_DESKTOP_DIR",
    "Pictures": "XDG_PICTURES_DIR",
    "Music": "XDG_MUSIC_DIR",
    "Videos": "XDG_VIDEOS_DIR",
}


def _windows_known_folder(key: str) -> Optional[Path]:
    """SHGetKnownFolderPath: the folder where Windows keeps it now (moved, or in OneDrive)."""
    import ctypes
    import uuid
    from ctypes import wintypes

    class _Guid(ctypes.Structure):
        _fields_ = [("data", ctypes.c_byte * 16)]

    guid = _Guid()
    ctypes.memmove(guid.data, uuid.UUID(_KNOWN_FOLDERS[key]).bytes_le, 16)
    found = ctypes.c_wchar_p()
    shell32 = ctypes.windll.shell32  # type: ignore[attr-defined]
    shell32.SHGetKnownFolderPath.argtypes = [
        ctypes.POINTER(_Guid),
        wintypes.DWORD,
        wintypes.HANDLE,
        ctypes.POINTER(ctypes.c_wchar_p),
    ]
    if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(found)) != 0:
        return None
    try:
        return Path(found.value) if found.value else None
    finally:
        ctypes.windll.ole32.CoTaskMemFree(found)  # type: ignore[attr-defined]


def _xdg_user_dir(key: str, home: Path) -> Optional[Path]:
    """The folder ~/.config/user-dirs.dirs names, or None (not set, or the home itself: disabled)."""
    config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "user-dirs.dirs"
    try:
        lines = config.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    for line in lines:
        name, _, value = line.strip().partition("=")
        if name != _XDG_NAMES[key]:
            continue
        value = value.strip().strip('"')
        path = Path(value.replace("$HOME", str(home), 1)) if value.startswith("$HOME") else Path(value)
        return path if path.is_absolute() and path != home else None
    return None


def folder_path(name: str, platform: Optional[str] = None) -> Path:
    """The folder a spoken name stands for: where this system really keeps it, else in the home."""
    key = FOLDERS.get(name.strip().lower())
    if key is None:
        raise LaunchError(f"'{name}' is not a folder ÆHub knows.")
    platform = platform or sys.platform
    home = Path.home()
    found: Optional[Path] = None
    try:
        if platform == "win32":
            found = _windows_known_folder(key)
        elif platform != "darwin":
            found = _xdg_user_dir(key, home)
    except (OSError, AttributeError, ValueError):
        found = None
    return found or home / key


def open_folder(name: str) -> Path:
    """Open a known folder in the file manager. Raises LaunchError."""
    if in_container():
        raise LaunchError("ÆHub runs in a container here: it can open folders only when it runs on your computer.")
    path = folder_path(name)
    if not path.is_dir():
        raise LaunchError(f"The folder {path} does not exist.")
    try:
        if sys.platform == "win32":
            os.startfile(str(path))  # type: ignore[attr-defined]  # noqa: S606 - a fixed folder in the user's home
            return path
        opener = _opener()
        if opener is None:
            raise LaunchError("No file manager is available here.")
        _detached(opener + [str(path)])
    except OSError as exc:
        raise LaunchError(f"The folder could not be opened: {exc.strerror or exc}.") from exc
    return path


__all__ = [
    "APPS_SETTING",
    "launch_desktop_entry",
    "AppConfigError",
    "FOLDERS",
    "LaunchError",
    "configured_apps",
    "folder_path",
    "in_container",
    "launch",
    "open_folder",
    "parse_apps",
]
