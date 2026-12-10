"""
@file backend/app/instant/installed_apps.py
@description The apps installed on this computer, found by name for the owner's own commands (ADR-093).

"apri spotify" opens Spotify even when it is not in the owner's app list
(AEHUB_APPS): the instant command looks the name up here. The agent's
open_app tool does not: the model opens only the apps the owner listed, so an
instruction hidden in a web page cannot start any program on the computer.

Where apps are found, the way the system's own menus find them:
- Windows: the Start menu shortcuts (.lnk) of the user and of all users;
- Linux: the .desktop entries of the applications folders (XDG, Flatpak,
  Snap), without the hidden ones.

The index is a small JSON file next to the other data (AEHUB_DATA_DIR, else
~/.cache/aehub), read when a name is looked up and nothing is kept in memory.
It is rebuilt when it is older than a day or when a name is not in it, so an
app installed a minute ago is found too. A scan reads only folder listings
and the .desktop files: well under a second.
"""

from __future__ import annotations

import configparser
import json
import os
import re
import sys
import time
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from app.instant.apps import LaunchError, in_container, launch_desktop_entry

INDEX_FILE = "installed_apps.json"
MAX_AGE_SECONDS = 24 * 3600
MAX_APPS = 2000

# Start menu entries that are not apps to open.
_NOT_APPS = re.compile(
    r"\b(uninstall|disinstalla|remove|readme|read me|leggimi|help|guida|manual|license|licenza|"
    r"release notes|changelog|website|sito web|documentation|documentazione)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class InstalledApp:
    name: str  # as the menu shows it: "Spotify", "Visual Studio Code"
    target: str  # the shortcut or .desktop file that opens it


def spoken(name: str) -> str:
    """A name as it is said: lowercase, no accents, letters and digits only."""
    text = unicodedata.normalize("NFKD", name.lower())
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


# ==============================================================================
# FINDING THE APPS
# ==============================================================================


def _windows_menus() -> List[Path]:
    folders = []
    for variable in ("APPDATA", "PROGRAMDATA"):
        root = os.environ.get(variable)
        if root:
            folders.append(Path(root) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    return folders


def _linux_menus() -> List[Path]:
    home = Path.home()
    data_home = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share")
    data_dirs = [Path(part) for part in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":") if part]
    folders = [data_home / "applications"] + [folder / "applications" for folder in data_dirs]
    folders += [
        data_home / "flatpak" / "exports" / "share" / "applications",
        Path("/var/lib/flatpak/exports/share/applications"),
        Path("/var/lib/snapd/desktop/applications"),
    ]
    unique: List[Path] = []
    for folder in folders:
        if folder not in unique:
            unique.append(folder)
    return unique


def _desktop_entry(path: Path) -> Optional[str]:
    """The name a .desktop file shows, or None when it is not an app to list."""
    parser = configparser.RawConfigParser(interpolation=None, strict=False)
    try:
        parser.read(path, encoding="utf-8")
    except (configparser.Error, UnicodeDecodeError, OSError):
        return None
    if not parser.has_section("Desktop Entry"):
        return None
    entry = parser["Desktop Entry"]
    if entry.get("Type", "Application") != "Application":
        return None
    if entry.get("NoDisplay", "false").lower() == "true" or entry.get("Hidden", "false").lower() == "true":
        return None
    name = entry.get("Name", "").strip()
    return name or None


def scan(menus: Optional[Iterable[Path]] = None, platform: Optional[str] = None) -> List[InstalledApp]:
    """The apps the system's menus list, one per name, sorted."""
    platform = platform or sys.platform
    windows = platform == "win32"
    folders = list(menus) if menus is not None else (_windows_menus() if windows else _linux_menus())
    found: Dict[str, InstalledApp] = {}

    for folder in folders:
        if not folder.is_dir():
            continue
        pattern = "*.lnk" if windows else "*.desktop"
        try:
            entries = sorted(folder.rglob(pattern))
        except OSError:
            continue
        for path in entries:
            if not path.is_file():  # a broken link left by an uninstaller
                continue
            name = path.stem if windows else _desktop_entry(path)
            if not name or _NOT_APPS.search(name):
                continue
            key = spoken(name)
            # The user's own entry wins: its folder comes first.
            if key and key not in found:
                found[key] = InstalledApp(name=name, target=str(path))
            if len(found) >= MAX_APPS:
                break

    return sorted(found.values(), key=lambda app: app.name.lower())


# ==============================================================================
# THE INDEX ON DISK
# ==============================================================================


def index_path() -> Path:
    data_dir = os.environ.get("AEHUB_DATA_DIR")
    folder = Path(data_dir) if data_dir else Path.home() / ".cache" / "aehub"
    return folder / INDEX_FILE


def _read(path: Path) -> Optional[List[InstalledApp]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return [InstalledApp(name=str(item["name"]), target=str(item["target"])) for item in data["apps"]]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def rebuild(path: Optional[Path] = None) -> List[InstalledApp]:
    """Scan the menus again and save the index."""
    path = path or index_path()
    apps = scan()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps({"built": time.time(), "apps": [asdict(app) for app in apps]}, ensure_ascii=False),
            encoding="utf-8",
        )
        temporary.replace(path)
    except OSError:
        pass  # the scan still answers this time
    return apps


def installed(path: Optional[Path] = None, fresh: bool = False) -> List[InstalledApp]:
    """The indexed apps; scanned again when asked, missing, broken or a day old."""
    if in_container():
        return []
    path = path or index_path()
    if not fresh:
        try:
            recent = time.time() - path.stat().st_mtime < MAX_AGE_SECONDS
        except OSError:
            recent = False
        apps = _read(path) if recent else None
        if apps is not None:
            return apps
    return rebuild(path)


def _best(apps: List[InstalledApp], words: str) -> Optional[InstalledApp]:
    """
    The app these words name: the exact name, else the one app whose name
    starts with them, else the one app that has them as whole words
    ("word" -> "Microsoft Word"). Two candidates: none, the engine asks.
    """
    if not words:
        return None
    exact = [app for app in apps if spoken(app.name) == words]
    if exact:
        return exact[0]
    for test in (
        lambda name: name.startswith(words + " "),
        lambda name: f" {words} " in f" {name} ",
    ):
        candidates = [app for app in apps if test(spoken(app.name))]
        if len(candidates) == 1:
            return candidates[0]
        if candidates:
            return None
    return None


# When a name was last missed and the menus scanned again: not more than
# once a minute, so sentences that only start like a command stay quick.
_last_rescan = 0.0
RESCAN_SECONDS = 60


def find(name: str, path: Optional[Path] = None) -> Optional[InstalledApp]:
    """The installed app with this name, scanning again when it is not known (once a minute at most)."""
    global _last_rescan
    words = spoken(name)
    if not words:
        return None
    found = _best(installed(path), words)
    if found is None and time.monotonic() - _last_rescan > RESCAN_SECONDS:
        _last_rescan = time.monotonic()
        found = _best(installed(path, fresh=True), words)
    return found


# ==============================================================================
# OPENING ONE
# ==============================================================================


def open_installed(app: InstalledApp) -> None:
    """Open an app found in the system's menus. Raises LaunchError."""
    if in_container():
        raise LaunchError("ÆHub runs in a container here: it can open apps only when it runs on your computer.")
    target = Path(app.target)
    if not target.is_file():
        raise LaunchError(f"{app.name} is no longer installed.")
    try:
        if sys.platform == "win32":
            os.startfile(str(target))  # type: ignore[attr-defined]  # noqa: S606 - a Start menu shortcut
            return
        launch_desktop_entry(target)
    except OSError as exc:
        raise LaunchError(f"{app.name} could not start: {exc.strerror or exc}.") from exc


__all__ = ["InstalledApp", "find", "installed", "index_path", "open_installed", "rebuild", "scan", "spoken"]
