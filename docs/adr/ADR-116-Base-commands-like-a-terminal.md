# ADR-116: Base commands read like a terminal, from one registry

## Status
**Accepted** (2026-12-17). PR 3 of the architecture plan (`analisi-architettura-aurora.md`): the base commands as a simplified terminal, `open <app>` first.

## Context
- The facts about a command lived in four places: the slash table and its usage lines (`app/instant/slash.py`), the fixed sentences of the computer's controls (`_SYSTEM` in `matcher.py`), a second catalog of keywords for the same controls (`_SYSTEM_INTENTS`), and two lists of "Italian" and "English" hint words to guess the language. Adding a control meant touching all four.
- A natural variation ("alza un po' il volume") was recognized by `hybrid_rank`: BM25 plus an embedding model, with thresholds tuned by hand. The answer could not be explained from the code, and the embeddings had to be loaded for a volume key.
- "/timer 10" worked, "timer 10" did not: the owner had to remember the slash to use the commands like a terminal.

## Decision
### One registry (`app/commands/registry.py`)
- `COMMANDS`: every command that can be typed, with its Italian and English name, kind (instant, model, interface), whether it takes words, whether it acts on the computer, the sentence it becomes and its usage line. The slash menu (`GET /api/instant/commands`), `/aiuto` and the usage answers are generated from it.
- `ACTIONS`: every control of the computer (volume, mute, play/pause, next, previous, screen lock, screenshot, pomodoro) with its tool, arguments, reply key, fixed sentences per language and **cue groups**.

### A terminal line (`app/commands/parser.py`)
- `name words`, with or without the slash, is the same command: "timer 10", "volume giù", "apri Spotify", "ricordami alle 18 di uscire".
- Without the slash only an instant command followed by its words is read this way. A bare word ("indietro", "ferma", "blocca") stays a sentence, and the model commands ("cerca ...") stay with the engine. A path (`C:\Users\...`, `/home/...`, `~/...`) is never a command.
- The runner tries the command line first, then the sentence as said; the language is the command name's, or the interface's when both languages say it the same way ("timer").

### Natural variations by their words (`app/commands/lexicon.py`)
- A short sentence (at most 8 words, not a question) is a control when every cue group of exactly one action has a word in it and every other word is filler ("un po'", "metti", "please"). "alza un po' il volume" is `volume_up`; "cambia il volume" (up or down?), "manda lo screenshot a Marco" (other words) and "che volume c'è?" go to the engine.
- `hybrid_rank` and the embeddings are no longer used for the computer's controls; they stay for the installed apps (ADR-093), where names are open-ended.

### Open on each system, and the first new commands (PR 4)
- **Folders where the system keeps them**: on Windows `SHGetKnownFolderPath` (Documents or Desktop moved to OneDrive or another drive); on Linux `user-dirs.dirs` from xdg-user-dirs (`~/Scaricati` on an Italian Fedora), honouring `XDG_CONFIG_HOME`. A folder pointing at the home itself, a relative path or an unreadable file falls back to the English name in the home, as before.
- **Microsoft Store apps** (Calculator, WhatsApp, Photos) have no Start menu shortcut: the daily scan adds what `Get-StartApps` lists, only packaged ids (`Name_publisher!App`), opened as `shell:AppsFolder\<id>` through `os.startfile`. A shortcut with the same name wins. No PowerShell, a timeout or broken JSON mean no Store apps. The index version is 3, so it is rebuilt once.
- **`/apps [words]`** (`/app` in Italian) lists what `/apri` can open: the owner's list and the installed apps, at most 30 names and how many more.
- **`volume 40`**, "metti il volume al 40%", "set the volume to 75": `media_control` takes `set_volume` with a `level` from 0 to 100: `pactl` on Linux, `osascript` on macOS, 50 presses down then `level / 2` up on Windows (the answer says the even level reached).
- **`timer 1h30m`**, `timer 45s`, `timer 1h 30m`: a duration typed like a terminal; whole minutes become minutes, the rest seconds.
- The numbered choice among apps ("2", "la seconda") was already there (ADR-093).

### Close (PR 5)
- "chiudi Spotify", "esci da GIMP", "close Spotify", `/chiudi Spotify`: when the app runs, Aurora asks "Chiudo Spotify? Rispondi sì" and waits two minutes in that conversation. "sì" closes it, "no" (annulla, cancel) leaves it open, any other sentence drops the question. Nothing runs before the "sì". When it does not run, the sentence goes to the engine ("chiudi la finestra") and `/chiudi` says it is not open.
- The close is the window's X: `taskkill /PID` without `/F` on Windows (the app may ask to save), SIGTERM elsewhere (`app/instant/processes.py`). The confirmed close runs through the Gateway as `close_app_confirmed` (MEDIUM, audited); the "sì" stands in for the approval card.
- `close_app` (MEDIUM) is offered to the model with `requires_approval`: a model never closes an app without the card. `force_close_app` (HIGH) kills; `/chiudi -f Spotify` asks the engine for it, so the HIGH approval card is shown.
- Which processes: the current user's own, whose program is the app's name, the program in AEHUB_APPS or the program its .desktop entry starts (not a `flatpak` or `env` launcher). Never ÆHub, the process that started it, nor the system's shell, session and audio (`PROTECTED`), whatever name is asked.

## Consequences
- A control or a command is one entry in the registry; the matcher, the parser, the help and the menu follow. `matcher.py` loses its four tables (709 → 408 lines); the three files of the instant commands are about 60 lines shorter in total, with the registry included.
- The same sentences are recognized as before (`tests/agent_engine/test_system_skill.py` unchanged), with no model to load.
- Next (PR 4 of the plan): `open` per system (Windows Store apps, known folders, Fedora's `xdg-user-dirs`), `apps`, `volume 40`, `timer 1h30m`, `close <app>` with confirmation, as entries of this registry.
- **Tests**: `tests/desktop/test_desktop_close_commands.py` (PR 5: confirm then close, no, another conversation, not running, protected and other users' processes, taskkill without /F, SIGTERM, forced close through the engine); `tests/desktop/test_desktop_open_commands.py` (PR 4: OneDrive and moved folders, xdg-user-dirs and its broken cases, Store apps and what is never started from `Get-StartApps`, volume levels on each system, durations, `/apps`); `tests/desktop/test_desktop_terminal_commands.py` (Windows and Linux: command lines with no slash and their language, bare words and paths that are not commands, natural variations and near misses, a registry that does not contradict itself, the help listing every command).
