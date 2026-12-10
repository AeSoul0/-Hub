# ADR-020: Desktop runtime — Tauri v2 with a bundled Postgres + pgvector

## Status
**Accepted** (2026-10-24, the user's decision on the database; the rest on a proposal of M14)

It settles the point ADR-018 left open: *"a dedicated ADR will decide whether the local sidecar uses an embedded Postgres or a SQLite adapter"*.

## Context
The exit of M14 asks for an install on a clean machine without Docker for the end user: install → onboarding → first approved run. Today the app is made of four containers (FastAPI, Next.js, `pgvector/pgvector:pg15`, `redis:7-alpine`). The M14 map (`ROADMAP.md`) found four ties to undo:

| Tie | Where |
|---|---|
| Postgres | SQLAlchemy (`app/core/db.py`), the legacy psycopg2 module `app/core/database.py` (hand-written SQL with `JSONB` and `ON CONFLICT`), pgvector's `Vector` type and the `tsvector` search of `MemoryStore`. |
| Redis | `app/core/event_bus.py` (live events for WebSocket and SSE) and `CacheService` (rate limits). |
| The frontend's origin | The session cookie is `SameSite=Lax`. A Tauri webview (`http://tauri.localhost`) calling `127.0.0.1:<port>` is another site, so the fetches leave without the cookie. |
| Weight | torch + sentence-transformers (the default embedder) and Playwright with Chromium. |

## Decision
1. **Database: a portable Postgres + pgvector inside the installer** (the user's decision). There is a single persistence backend, the same as Docker and CI, and the legacy module and the `tsvector`/pgvector search stay as they are.
   - The binaries are those of the PostgreSQL install of the `windows-latest` runner (`PGROOT`, the official EDB build), reduced to `bin`, `lib` and `share`. pgvector is compiled from its tag in the same job (`nmake /F Makefile.win`).
   - The major version is the runner's, not compose's: desktop data and Docker data are never shared. A new major version on an existing install needs `pg_upgrade`, so the installer changes it only with a dedicated migration step.
2. **The database's life cycle in the Python process, not in Rust.** `backend/desktop.py` (the *sidecar*) does the following:
   - it picks the per-user data folder: `%LOCALAPPDATA%\AEHub` on Windows, `~/.local/share/aehub` elsewhere, or `AEHUB_DATA_DIR`;
   - on the first start it runs `initdb` with `scram-sha-256` and a random password saved in the system keyring (service `aehub`, like the M12 launcher);
   - it starts Postgres with `pg_ctl` on `127.0.0.1` only, on a free port chosen at startup;
   - it creates the `vector` extension;
   - on close it stops Postgres, and at startup it recovers a `postmaster.pid` left by an abrupt stop.

   So the life cycle is tested with pytest, in CI too with the system binaries.
3. **No Redis on the desktop.** `AEHUB_EVENT_BUS=memory` (or `REDIS_URL=memory://`) uses an in-process bus and cache. On the desktop there is one process and one user, so no broker is needed. Docker stays on Redis.
4. **Same origin.** The backend also serves the frontend, exported as static files (`output: "export"`, the folder in `AEHUB_FRONTEND_DIR`). The Tauri window opens `http://127.0.0.1:<port>/desktop/launch?token=…`:
   - the token is single use, generated at every start, valid a few seconds and exchanged for the admin session cookie;
   - the token reaches Tauri only on the sidecar's stdout pipe.

   No CORS needs opening and the cookie stays `HttpOnly`.
5. **Loopback security, in every mode.**
   - A `Host` check (`localhost`, `127.0.0.1`, `[::1]` plus `AEHUB_ALLOWED_HOSTS`) against DNS rebinding.
   - An `Origin` check on the methods that write. For `SameSite` ports do not count, so any page on `localhost:<another port>` is *same-site* and would carry the cookie with it.
6. **Packaging the sidecar: a copy of the official CPython interpreter** (CI's, 3.12), with `site-packages` emptied and reinstalled from `backend/requirements-desktop.txt`. No PyInstaller: the skills load with dynamic imports (`load_from_package`), which a frozen executable would lose. The desktop leaves torch out: see point 9. The sidecar starts with `python -I`, so `PYTHONPATH` and user packages do not count.
7. **The Tauri v2 shell (`desktop/`).**
   - It starts the sidecar with its stdin pipe open, reads one JSON "ready" line (`{"url": …}`) and opens the window.
   - When the window closes it closes stdin: the sidecar stops uvicorn and Postgres.
   - If Tauri dies, the pipe closes all the same.
   - The window shows only ÆHub. Anything else opens in the system browser, http and https only: a link, a page asked for in a new window, a sign-in page (ChatGPT, Google, an MCP server). That browser has no ÆHub session, so in the desktop app a sign-in ends on a page that says to go back to the window, and the window reads the state again when it gets the focus.
   - One engine at a time owns the data folder (`engine.lock`, freed by the system even when the engine is killed). A Postgres server still running there when the lock is free was left by an engine that did not finish closing: the next one stops it and starts its own.
   - A `postmaster.pid` whose number belongs to another program (a crash, then a restart of the computer) is stale: it is removed, and nothing is stopped. A database that stops under the running app gets a 503 with a sentence ("The database is not reachable"), not a cut connection; the next start recovers it.
8. **Distribution.**
   - A per-user NSIS installer, without administrator rights.
   - The files and folders keep the ASCII name `AEHub` (GitHub renames release assets with Æ, and an update finds the install folder and registry keys by that name). What the owner reads says ÆHub: the installer's title and pages (`windows/installer.nsi`, Tauri's template with `Name` changed), the shortcuts and Settings → Apps (`windows/hooks.nsh`), and the files' labels on the release page.
   - Updates with Tauri's updater plugin, signed with the updater key and published as a GitHub Release. The user generates the key pair (`npx tauri signer generate`): the private key goes only in CI's secrets, the public one in `tauri.conf.json`. Until the key exists the updater is off and updating means reinstalling.
   - **No Authenticode signature for now:** it costs money, and without it SmartScreen shows a warning. It is added when the user has a certificate.
9. **The desktop's embedder: to be confirmed with the user.** Proposal: local ONNX (`fastembed`, all-MiniLM-L6-v2, the same 384 values as today) instead of torch, which alone weighs more than a gigabyte. Until the decision the desktop uses `AEHUB_EMBEDDER=hash`. Playwright's browsers are downloaded on the first use of the browser skill.

## Trade-offs
- **Pro**
  - One database in the whole project, so no second implementation of the hybrid search to maintain.
  - The engine, the tests and the evals do not change.
  - The sidecar can be tested without Tauri.
- **Con**
  - The installer carries Postgres (about 60–80 MB after the reduction) and one more process to manage.
  - pgvector must be compiled for Windows in CI.
  - An abrupt stop leaves a `postmaster.pid` to clean up.
  - The in-process bus works for one process only, and the desktop will never scale horizontally (a personal, local-first target).

## Consequences
- New files:
  - `backend/desktop.py` and `backend/app/desktop/`: the managed Postgres, the launch token, the static files;
  - `backend/requirements-desktop.txt`;
  - `desktop/`: the Tauri project;
  - a `windows-latest` CI job that builds the installer.
- The Host and Origin check also applies to Docker. Whoever exposes the API on the LAN (`AEHUB_HOST=0.0.0.0`) must add their host to `AEHUB_ALLOWED_HOSTS` and their origin to `AEHUB_ALLOWED_ORIGINS`.
- A run's view moves from `/control-plane/runs/<id>` to `/control-plane/runs/view?id=<id>`, because the static export has no dynamic routes.
- Docker Compose stays the environment for development and CI.
