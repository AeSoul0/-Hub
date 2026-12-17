# ADR-113: Slash commands run without a model

## Status
**Accepted** (2026-12-16). Roadmap point 13: commands and app actions that run locally with no model connected; the ones that need a model say so.

## Context
- The instant commands (ADR-035) already run "apri Spotify" or "timer di 5 minuti" with no model, but they are guessed from a sentence: a sentence they do not recognize goes to the engine, which may have no model at all.
- The only slash command was `/stop` (`execute_slash_command`), and it only *said* "operation interrupted": nothing was stopped. Any other text starting with `/`, a path like `/home/marco/note.txt` included, got "Unknown command" and never reached the engine.
- The Nucleo had no way to discover what can be done without a model.
- T3 Code (MIT) opens a menu when "/" starts the token at the cursor (`detectComposerTrigger` in `apps/web/src/composer-logic.ts`), filters it as you type, and runs `/model` and `/clear` in the interface itself. The menu's behaviour follows it; no code was copied.

## Decision
### The commands (`app/instant/slash.py`)
- Since ADR-116 the list of commands is `app/commands/registry.py` and the same commands also run with no slash ("timer 10").
- A command is `/name` or `/name words` at the start of the text, the name in letters only: `/home/marco/note.txt` (a second `/`) and `/123` are not commands and go to the engine.
- Each has an Italian and an English name, both accepted; the answer follows the name used (the interface's language when the two are the same word, like `/timer`).
- Three kinds:
  - **instant**: `/apri`, `/volume`, `/pausa`, `/avanti`, `/indietro`, `/blocca`, `/screenshot`, `/timer`, `/ricordami`, `/pomodoro`, `/ferma`. Each becomes the fixed sentence the instant matcher already knows ("/volume su" → "alza il volume", "/timer 10" → "timer di 10 minuti") and runs through `try_instant`: the Tool Gateway, its policy and audit, no model, no Critic, no cost. They run also when `AEHUB_INSTANT_COMMANDS` is `off`, because that setting is about guessing from sentences and a slash command is explicit.
  - `/ferma` (`/stop`) cancels the live runs of this conversation's session that belong to whoever typed it, like each run's Stop; it replaces the old `/stop`, which stopped nothing.
  - **model**: `/cerca` and `/riassumi` become the engine's request ("Search the web and answer with the sources: ..."); they need a model.
  - **interface**: `/nuova`, `/voce` are done by the Nucleo without sending anything; `/aiuto` is answered by the backend with the list.
- What cannot run is **answered at once, never sent to the engine**: an unknown command (with "/aiuto"), wrong words (with how it is used), an app or folder that is not found, a computer control where ÆHub is not on the PC (a container). So a slash command never waits for a model that may not be there.
- `execute_slash_command` is removed: `/ask` sends every text to `generate_ai_response`, where the slash commands are read first (`respond.py`), in the conversation's own session, timed as instant.

### The menu (`GET /api/instant/commands`, `SlashMenu.tsx`)
- The API lists the commands (ids, names, kind, whether they take words, whether they act on the computer), whether the computer is in reach, and `model_problem`: the first error of the configuration check that is not about the home devices, translated, or null.
- The Nucleo opens the menu when the field is "/" plus a name with no space yet; it filters by both names, ignoring accents. ↑ ↓ choose (the field keeps the focus, `aria-activedescendant`), Enter or Tab use, Esc closes. A command that takes words puts "/name " in the field; one that does not is sent at once. A computer command where the computer is out of reach is shown disabled with why; the model commands are tagged "uses the model", and the menu shows `model_problem` when there is one. The field stays a textbox (`aria-autocomplete="list"`), so every existing test and assistive reading of it holds.

## Consequences
- Timers, reminders, the computer's controls, apps and folders work with no model connected, and the owner can see which commands need one.
- A path typed at the start of a command reaches the model again instead of "Unknown command".
- The descriptions of the commands are the app's texts (`slashText.ts`); a command added to the backend needs its texts there (the menu shows its name only until then).
- With the message queue of roadmap point 5 (PR #310), a slash command typed while a run works should be sent at once, not queued: to be reconciled when both are merged.
- **Tests**: `tests/agent_engine/test_slash_commands.py` (parser, sentences, every refusal answered without the engine, `/ferma` only on this conversation's runs, the model commands, a path, the API); `frontend/tests/slash.test.tsx`; `tests/desktop/test_desktop_slash.py` (no model configured: the menu, the keys, an instant timer, a reminder with non-ASCII words, refusals, `/nuova`, and no request to the model server, in Italian at 360 px and English at 1280 px).
