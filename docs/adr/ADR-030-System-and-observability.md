# ADR-030: System and observability (F9)

## Status
**Accepted** (2026-11-06, the ninth milestone of the frontend roadmap, F9)

## Context

| Gap | Detail |
|---|---|
| State | The database, the event bus and the app's version were not visible. Only `/health` said anything, and it always answers "ok" |
| Start-up parameters | The database, Redis, host, origins and folders are read at start-up, and the Control Plane did not show them |
| Flight recorder | Every engine event lands in a JSONL file, but it could be read only run by run |
| Evals | They ran only from the command line |
| Access key | It could not be changed without editing the keyring by hand |
| RAM (the user's request, ROADMAP §5, F9) | The voice stayed in memory forever, and there was no way to see how much RAM ÆHub uses |

## Decision

### 1. A SYSTEM page and an `/api/system` API, for the admin only

| Part | What it shows |
|---|---|
| State | The app's version, desktop or server, Python, and the uptime |
| Database | A `SELECT 1` with its response time |
| Event bus | In memory, or Redis with a 2-second `PING` |
| Errors | The reason, never a password |

### 2. Start-up parameters, read-only
The list is fixed: database, Redis, bus, host, origins, the data, working and voice model folders, the skill index, the flight recorder, the devices file, the PostgreSQL programs and the frontend.
- Each says whether it comes from the environment, is the default, or is not set.
- A password inside a URL becomes `***`, and no key is in the list.
- They change only with a restart: that is why they are not settings.

### 3. RAM per process, with psutil (already a dependency)

| Process | How it is found |
|---|---|
| The backend, voice included | The models load in its own process |
| The bundled PostgreSQL | Read from `postmaster.pid`; the desktop app now passes `AEHUB_DATA_DIR` for it |
| The browser's Chromium | A child of the backend |
| The window's WebView2 | A child of the desktop app |
| Total and free RAM | Of the computer |

### 4. The voice frees itself
A new setting, `AEHUB_VOICE_IDLE_MINUTES` (default 15, 0 = never).
- A check every minute drops from the cache the engines unused for that long. Whisper and Piper leave memory and reload at the next sentence: 1–2 seconds more, that time only.
- A sentence being spoken keeps its engine until it ends.
- `AEHUB_VOICE` also becomes a setting with no restart: the voice turns on and off from VOICE.

### 5. Desktop updates
- The app passes its version to the engine (`AEHUB_APP_VERSION`).
- On request, the page reads `latest.json` from the updater's own address and says whether a newer version exists.
- Installing stays with the app, which asks at start-up and installs only a signed package.

### 6. Flight recorder: search and export
- Filters: text, type (exact, or a family such as `tool`), run (with its subagents) and time range.
- The search shows the 200 most recent events; the export downloads every event found as JSONL, oldest first.
- Only the asker's own workspace is ever read. A damaged line is skipped.

### 7. Evals from the interface, in a child process

```mermaid
sequenceDiagram
    actor Owner
    participant API as ÆHub API
    participant Child as Eval process (offline)
    Owner->>API: start the evals
    API->>API: one at a time; strip keys, tokens, passwords, URLs from the environment
    API->>Child: python evals/run_evals.py
    Note over Child: simulated models, in-memory database, no cost
    Child-->>API: report (+ release gate when evals/baseline.json exists)
    API-->>Owner: the page follows the run until it ends
```

- The suite changes the process's global state (database sessions, skill registry, bus, environment), so it never runs inside the API: real runs go on.
- With `evals/baseline.json` (a source checkout) it is the release gate; without it (the desktop app) it gives only the report.

### 8. Rotating the access key
- A new random key goes to the keyring and works at once.
- Every other session is closed; the clicker's stays.
- The key is shown once, in the response, and the audit (`access_key.rotate`) does not contain it.
- It asks for a confirmation (without it: 428).
- Without a keyring (a server started from the environment) rotation is refused: it would be lost at the restart.

### 9. Backend warnings and errors
The last 300 log messages at WARNING or above, in memory. Nothing on disk, and a restart clears them.

## Consequences
- The interface coverage (`docs/coverage/frontend-coverage.md`) goes from 87% to 100% of the rows. F10 checks that the table left out no backend function; the `v1.0.0` tag comes after the migration to Pydantic AI (P1).
- **WebView2 with the window minimized** (memory at the low level, the sphere still) leaves F9 and moves to the desktop app block (the user's decision of 2026-11-24), because it depends on Tauri, suspended today. The ROADMAP wants it only if it frees RAM visibly, and it must be measured on the real app. The page now shows the window's RAM, so it can be.
- The Rust line that passes the version is not compiled in CI while the Tauri build runs only on tags (the user's choice of 2026-11-04).
- An eval started from here takes a second Python process for a few tens of seconds, with 200–300 MB.
