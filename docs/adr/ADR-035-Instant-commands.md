# ADR-035: Instant commands

## Status
**Accepted** (2026-11-26). The user's request of 2026-11-25: trivial commands, such as opening an app, start without an LLM, or with steps already defined, to always get the fastest possible answer.

## Context
- **Every command went through the engine:** triage, one or more model turns, the Critic, the answer.
- **Cost:** for "open Spotify" or "turn on the kitchen light", that is seconds and some spend, for an action with nothing to understand.
- **Opening a PC app:** no tool did it.
- **Where the backend runs:** in Docker it does not see the PC's apps; in the desktop app or with a local backend it does.

## Decision

```mermaid
flowchart LR
    C[Command, text or voice] --> M{matcher: whole sentence<br/>in a fixed form, known object?}
    M -- no --> E[Engine: triage, model, Critic]
    M -- yes --> G{Tool needs approval<br/>or is unavailable?}
    G -- yes --> E
    G -- no --> T[Tool Gateway, no model:<br/>policy, schema, audit]
    T --> R["Fixed sentence: 'Opening Spotify.'<br/>Nucleo: 'instant · N ms'"]
```

### 1. Recognition without a model (`app/instant/matcher.py`)
A command is instant only if the whole sentence has one of the fixed forms, in Italian or English:

| Form | Examples |
|---|---|
| Open an app | apri, avvia, lancia, fai partire, esegui; open, launch, start, run |
| Open a folder | apri la cartella … / open the … folder |
| A light | accendi, spegni; turn/switch on/off |
| Lock | chiudi a chiave, blocca; lock |

**How the object is recognised:**
- after the verb, only filler words are removed (articles, "luce della", "the … light", "porta di");
- what remains must be exactly the name or id of something the user declared: an app of the list, a known folder, a home light or door;
- "Aurora", "per favore", "please" around the command do not count.

**Still goes to the engine:**
- a sentence with several actions ("open Spotify and play the playlist");
- an unknown name;
- one more detail ("at 50%");
- unlocking a door.

So a wrong recognition costs nothing: at worst the normal, slower path is taken.

### 2. Execution through the Tool Gateway
- The recognised tool goes through `app/runtime/direct_tool.py`, the same model-less call as the Home page: policy, schema, audit with the hash chain.
- A tool that needs approval, or is unavailable here, leaves the command to the engine.
- The answer is a fixed sentence in the language spoken ("Apro Spotify.", "Cucina: light on.").
- The Nucleo marks it "instant · N ms".

### 3. One entry point
The check is in `orchestrator.generate_ai_response`, so it applies to text, voice and the WebSocket. An unexpected error of the fast path leaves the command to the engine.

### 4. The `apps` skill (`app/skills/apps_skill.py`)
Also used by the engine in complex commands:

| Tool | Risk | What it does |
|---|---|---|
| `open_app(app)` | MEDIUM | Only a name of the `AEHUB_APPS` list |
| `open_folder(folder)` | LOW | Downloads, Documents, Desktop, Pictures, Music, Videos, in the home folder |

**How an app starts:**
- the program starts detached, with fixed arguments and no shell;
- on Windows with `DETACHED_PROCESS`, so with no terminal window;
- links, `.lnk` files and URIs (`spotify:`) go through the system's default opener.

**In a container** (`/.dockerenv`, or `AEHUB_IN_CONTAINER=1` in the image) the skill offers no tool: the apps are on the PC, out of reach.

### 5. Settings

| Setting | Values |
|---|---|
| `AEHUB_INSTANT_COMMANDS` | `on` (default) or `off`; off, everything goes to the engine |
| `AEHUB_APPS` | JSON name → program (a path, a command, a link, or a list of program and arguments). Edited from Settings → Apps, one row per app; validated like every setting; the skill reads the list again at save and at start-up |

## Consequences
- **Speed:** from the sentence to the action takes 6–13 ms in the tests (SQLite), against the seconds of an engine round. With voice, the recognition and the synthesis add their time.
- **No run, no Critic and no cost** for an instant command. The Gateway's audit stays, and the Nucleo shows the answer with its time.
- **Docker:** lights and doors work, because they go through MQTT; the PC's apps and folders do not, and the engine says so.
- **Home page:** now uses the same shared function to call a tool without a model.
- **Tests:**
  - `tests/agent_engine/test_instant_commands.py`: recognition, positive and negative; validation of the list; a real, detached start; the whole path with audit, with no engine start; off, tool disabled, container.
  - `frontend/tests/instant.test.tsx`: the note in the Nucleo and the apps editor.
- **Two bugs found by trying the real app** (backend with the static frontend, new database), fixed with their tests:
  - **Settings blocked.** On a new install the Critic still uses the Worker's model, and every save was refused for the routing: language, "don't show again", the apps list, even Aurora. Now the Critic check fires only when the change touches the models (`OPENAI_MODEL`, `AEHUB_CHECKER_MODEL`, `AEHUB_MODEL_ROLES`).
  - **Reload stuck.** Reloading a page served by the backend (desktop app) stayed on "Checking the session…". The 304 response got the API's strict CSP, which the browser copied onto the cached page, blocking its scripts. Now a 304 keeps the page's CSP.

## Alternatives considered

| Alternative | Why not |
|---|---|
| A small local model to understand the intent | More tolerant of phrasing, but hundreds of MB of RAM and less predictable answers. Fixed forms plus the declared list are enough for these commands; a model can be added for the uncertain cases only, if ever needed |
| A hidden terminal with free commands | More powerful, but Aurora or a sentence heard by mistake could start anything. The user's own list, with no shell, keeps the risk at MEDIUM |
| A short run on the Runs page for each instant command | Extra writes at every command. The audit is enough to know what happened |
