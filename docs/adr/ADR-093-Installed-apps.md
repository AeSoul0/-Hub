# ADR-093: The apps installed on the computer, for the owner's own commands

## Status
**Accepted** (2026-12-10). Requested by the owner: "apri <app>" should open any app installed on the computer at once, without listing each one first, and without keeping anything heavy in memory.

## Context
- Until now ÆHub opened only the apps listed in SETTINGS → Apps (`AEHUB_APPS`, ADR-035), both for the owner's instant commands and for the agent's `open_app` tool. Each app had to be typed in by hand, with its path.
- The two callers are not equally trusted. An instant command is the owner's own sentence, typed or spoken. The agent's tool call is chosen by a model that may have read a web page or a document with hidden instructions (T01). Opening any program on the computer is a fine power for the first and a risk for the second.
- The systems already keep a list of what is installed, in the form their own menus use: Start menu shortcuts (`.lnk`) on Windows, `.desktop` entries in the applications folders on Linux (XDG, Flatpak, Snap).

## Decision
1. **An index of the installed apps** (`app/instant/installed_apps.py`). It reads the menus: the user's and all users' Start menu on Windows; on Linux the `.desktop` entries of type Application that are not hidden (`NoDisplay`, `Hidden`). Uninstallers, readmes, help and website entries are left out. The user's own entry wins over the system's.
2. **On disk, not in memory.** The index is a small JSON file in the data folder (`installed_apps.json` beside the database; `~/.cache/aehub` without one). A lookup reads it and keeps nothing. It is rebuilt when it is a day old, or when a name is not in it (so an app installed a minute ago is found), at most once a minute. A scan reads folder listings and `.desktop` files only.
3. **A name as it is said.** Lowercase, no accents, letters and digits. The exact name wins. Otherwise the one app whose name starts with the words, or the one that has them as whole words ("code" → "Visual Studio Code"). When two apps fit, none is chosen and the sentence goes to the engine.
4. **Only the owner's commands use it.** The instant matcher tries it last, after the owner's list and the folders. A match runs as `open_installed_app` through the Tool Gateway with `open_app`'s contract (MEDIUM, no approval): policy, audit with the hash chain, `AEHUB_DISABLED_TOOLS`. It is **not** a registered tool: the model is never offered it, and `open_app` still opens only the listed apps.
5. **Opening.** Windows hands the shortcut to the shell (`os.startfile`). Linux launches the `.desktop` entry with `gio launch` (or `gtk-launch`): `xdg-open` would open the entry as a text file. The same applies to a `.desktop` file in the owner's list.
6. **Find my apps.** SETTINGS → Apps lists the installed apps (`GET /api/tools/installed-apps`, owner only; `?fresh=true` scans again), with a search. **Add** puts one in the list, with the shortcut or entry as its program, so the agent may open it too.
7. **In a container** there are no installed apps: the index is empty and the page says why.

## Consequences
- "apri Spotify" works the moment Spotify is installed, with no setup; the answer is instant, with no model.
- An injected instruction still cannot make the agent start a program the owner did not list (T28).
- The tests never read the machine's own menus: a fixture in `tests/conftest.py` gives empty menus and a throwaway index; the index's own tests give theirs (`tests/agent_engine/test_installed_apps.py`).
