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

## Consequences
- A control or a command is one entry in the registry; the matcher, the parser, the help and the menu follow. `matcher.py` loses its four tables (709 → 408 lines); the three files of the instant commands are about 60 lines shorter in total, with the registry included.
- The same sentences are recognized as before (`tests/agent_engine/test_system_skill.py` unchanged), with no model to load.
- Next (PR 4 of the plan): `open` per system (Windows Store apps, known folders, Fedora's `xdg-user-dirs`), `apps`, `volume 40`, `timer 1h30m`, `close <app>` with confirmation, as entries of this registry.
- **Tests**: `tests/desktop/test_desktop_terminal_commands.py` (Windows and Linux: command lines with no slash and their language, bare words and paths that are not commands, natural variations and near misses, a registry that does not contradict itself, the help listing every command).
