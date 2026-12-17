# Repository inventory

The state of the repository on 2026-12-09, at `v1.0.0`, with the module splits and the CI layout of 2026-12-10 (ADR-081 addendum, ADR-094). The M0 version of this file described the first prototype; it is summarized at the end, under **History**.

## 1. Folders

### Backend (`backend/`)
A FastAPI application (Python 3.12). `main.py` mounts the routes, the security middleware and, in the desktop app, the static frontend. `desktop.py` is the desktop app's sidecar: PostgreSQL and the API on `127.0.0.1`.

- `app/agent_engine/`: the A.U.R.O.R.A. engine.
  - the loop, the Critic, routing by role and the circuit breakers;
  - the Context Manager, budget and limits, delegation;
  - the Pydantic AI adapter (`adapters/`), the durable state (`state/`) and approvals (`approval/`);
  - the loop is in `runtime.py`; its parts are in `runtime_start.py`, `runtime_loop.py`, `runtime_turns.py` (the worker's turns of an attempt), `runtime_proposals.py` (the tool calls of a turn), `runtime_tools.py`, `runtime_limits.py`, `runtime_resume.py`, `runtime_state.py`, `runtime_subagents.py`, `runtime_critic.py` and `runtime_host.py` (ADR-081);
  - `classes.py`, `render.py` and `timings.py`: leaves shared by the loop and the Context Manager;
  - `reply/`: the answer as the user gets it: `streaming.py`, the draft while the model writes (ADR-040); `spoken.py` and `voice_version.py`, the spoken version (ADR-049, ADR-079); `style.py`, the writing rules (ADR-087);
  - `planning/`: `plan_view.py`, the plan as the model reads it; `plan_estimate.py`, the estimate of a long task (ADR-054);
  - `restart.py`: the runs a restart interrupted (ADR-053).

  See `AEHUB_ENGINE_V1.md`.
- `app/contracts/`: the engine's models and errors, shared by the core and the engine (ADR-081).
- `app/llm_config/`: providers, prices, roles and model chains, read by the settings and by the engine (ADR-081); `chatgpt_plan.py`, the owner's ChatGPT plan as a provider: sign-in, tokens, limits (ADR-092).
- `app/runtime/`: the Tool Gateway (its audit records written off the event loop, ADR-094), the audit hash chain, a tool call without a model (`direct_tool.py`) (the old `aurora.py` facade was removed: callers use `AgentEngine.execute`).
- `app/api/`: the HTTP and SSE routes. The exact list is in `tests/security/test_api_surface.py`, the reference in `docs/developers/api.md`. Among them: `access_devices.py`, the owner's other devices (ADR-089); `notifications.py`, the inbox and the `/api/v1` client routes, pinned by `docs/developers/client-api-v1.json`; `runs.py`, the Runs endpoints, with what they read in `run_views.py` (live, history, detail, timeline) and `run_stats.py` (the spend dashboard) (ADR-081).
- `app/core/`:
  - the database, Alembic migrations and the one clock in UTC (`clock.py`, ADR-051);
  - the event bus and the cache (Redis, or in process);
  - security: `security.py` is the entry point and re-exports `principal.py` (the Principal, roles, workspace policy, budget, task context), `identity_service.py` (sessions and the session cookie), `policy_engine.py` (the authorization of tool calls) and `request_origin.py` (origins, hosts, cross-origin writes) (ADR-081); middleware, guardrails, the SSRF protection and its pinned proxy, the login block (ADR-055), the encrypted vault (ADR-059);
  - runtime configuration, interface messages (`messages.py`, `messages_it.py`), telemetry.
- `app/memory/`: long-term memory (`store.py`: `MemoryStore`, pgvector and full-text search; `retrieval.py`: chunking, BM25, Reciprocal Rank Fusion, stemming, re-exported by `store.py`; `embeddings.py`: the pinned embedding model, ADR-042).
- `app/documents/`: the index of the working folder with citations (`index.py`), background indexing (`background.py`, ADR-069), Word, Excel and PowerPoint (`office.py`, ADR-070), OCR of scanned PDFs (`ocr.py`, ADR-071).
- `app/commands/`: the base commands like a terminal (ADR-116): the one list of commands and of the computer's controls (`registry.py`), a command line with or without the slash (`parser.py`), natural variations recognized by their words (`lexicon.py`).
- `app/instant/`: instant commands (ADR-035): recognition without a model (`matcher.py`), the app list (`apps.py`), the apps installed on the computer (`installed_apps.py`, ADR-093), reminders kept in PostgreSQL (`reminders.py`, ADR-089), the run through the Tool Gateway (`runner.py`); `approvals.py`, the short question of a waiting run and the "yes" or "no" that decides it (ADR-037).
- `app/skills/`: the skills and their tools:
  - web, browser, sandbox, memory, documents and home;
  - files (ADR-036): list, find, search inside, read and write files in the folders the owner chooses; replacing and deleting wait for an approval;
  - apps (ADR-035): open the listed apps and the known folders, also from instant commands;
  - system: volume, media keys, screen lock, screenshot (ADR-043, ADR-075);
  - plans (`plan_skill.py`, ADR-047): the steps of a long task, saved with the run;
  - Google Calendar and Gmail (`google_skill.py`, ADR-046);
  - delegation to subagents;
  - imported `SKILL.md` skills;
  - the MCP client (ADR-033, ADR-088): the tools of the allowed servers, high risk until the owner lowers it above its floor (ADR-091); what a server says about its tools (schemas, regexes, hidden characters) is checked in `mcp_schema.py` (ADR-094);
  - the interface (ADR-034): Aurora changes the language of the pages and the notice about the voice language;
  - the skill index.
- `app/voice/`: local voice (faster-whisper, Piper), optional ElevenLabs and SpaceXAI (`engines.py`); the one voice path (`pipeline.py`); the wake word models (`wake.py`, ADR-041); the language of each ElevenLabs voice (`languages.py`).
- `app/google/`: OAuth with PKCE (`oauth.py`) and the Google API calls (`api.py`) for the owner's account (ADR-046).
- `app/files/trash.py`: ÆHub's trash for `delete_path`, with restore and expiry (ADR-044).
- `app/home/`: home devices over MQTT.
- `app/system/`: the SYSTEM page: status, the flight recorder, the evals, the access key rotation (`access_key.py`) and the encrypted backup (`backup.py`, ADR-060).
- `app/desktop/`: keys in the keyring, the launch of the desktop app and its embedded PostgreSQL.
- `app/evaluation/`: the eval suite and release gate (`engine.py` runs the cases, `environment.py` the isolated environment, `report.py` the metrics and the gate), the retrieval and tool choice benchmarks, the performance measure.
- `app/domain/models/`: the SQLAlchemy models, the source of the Alembic revisions.
- `app/agents/`: the request orchestrator (`orchestrator.py`, its two endpoints: text, voice, `/` commands); the rest of a command is in `command/`: `channels.py`, `prompt.py`, `speech.py`, `shortcuts.py` (approvals in a word, instant commands, parked and stopped runs), `live.py`, `respond.py` (`generate_ai_response`) (ADR-081).
- `app/workers/`: the Docker sandbox (`sandbox.py`) and its Compose service (`sandbox_service.py`). In the desktop app, without Docker the two code tools are not offered, and with Docker installed but stopped they answer at once with what to do; code never runs on the host (ADR-094). The budget is in `app/agent_engine/budget.py`.
- `alembic/`: the schema revisions (ADR-031).

### Frontend (`frontend/`)
Next.js 16 with React 19 and TypeScript. The interface is in English, Italian, or a language generated from English (ADR-034, ADR-080), with a deep-blue space theme and squircle corners.
- `src/app/`: the pages. The home is the Nucleo (`/`); the Control Plane is under `/control-plane`. `favicon.ico` and `icon.png` are the desktop app's icon (`desktop/src-tauri/icons/`), so the tab and the app look the same.
- `src/components/`: the components of the Nucleo and of the Control Plane.
- `src/lib/`: the API client and its types generated from the backend's schema (`api/gen/schema.ts`, ADR-050), live events, page logic; `nucleo/wake.ts` and `nucleo/wakeListener.ts` recognize the wake word in the page (onnxruntime-web, ADR-041).
- `src/locales/`: the interface catalogs; `en.json` is generated from the English texts.
- `tests/`: Vitest tests (Testing Library, jsdom).

### Desktop (`desktop/`)
The Tauri desktop app for Windows (NSIS installer) and Fedora (RPM), ADR-020: `src-tauri/` (Rust: the window, the engine sidecar, the signed updater), `ui/`, `scripts/` (bundle, signing, the Windows and Fedora smoke tests, the update manifest). Released since v1.0.1 from `v*` tags, which `.github/workflows/release.yml` creates when main deserves one (ADR-090).

### Other
- `tests/`: the backend tests (pytest): engine, security, database, desktop and units.
- `evals/`: the four offline gates and their baselines: `run_evals.py` (`baseline.json`), `run_retrieval.py` (the `retrieval/` corpus), `run_tool_choice.py` (`tool_selection/` requests) and `run_perf.py`.
- `scripts/`:
  - `aehub.py`, the launcher, with the keys in the keyring;
  - `demo.py` (`make demo`);
  - `check_headers.py`: every source file opens with its `@file` / `@description` header;
  - `check_client_contract.py`: the `/api/v1` client API still matches `docs/developers/client-api-v1.json` (ADR-089);
  - `release_decision.py`: whether main deserves a release, and which version (ADR-090);
  - `check_file_sizes.py`: every frontend file stays within 400 lines and every backend module within 800; `mcp_bridge.py` left the exception list once split into `mcp_servers.py` and `mcp_connection.py`, and no backend module is longer (Z2, ADR-081, ADR-094);
  - `ci_tested.py`: the release gate, whether the four test checks were green on a commit (ADR-090);
  - `check_embedding_pin.py`: the pinned embedding model (ADR-039);
  - `check_frontend_perf.py`: the frontend's weight and its Lighthouse score (ADR-077);
  - `export_openapi.py`: the backend's schema in `frontend/openapi.json` (ADR-050);
  - `api_docs.py`: `docs/developers/api.md`, generated from that schema (ADR-083);
  - `screenshots.py`: the pictures of the guide, taken from the real pages (ADR-083);
  - `translate.py` (and `translate_glossary.json`): an interface language generated from English (ADR-080);
  - `train_aurora.py` and `aurora_wake.py`: the "Aurora" wake word, trained on synthetic voices (ADR-067);
  - `codespace.sh` and `codespace_models.py`: ÆHub in GitHub Codespaces (`.devcontainer/devcontainer.json`): PostgreSQL with pgvector, the backend, and the pages served by the backend on one port.
- `docs/`: the user guide (`guide.md`), installation, API usage, the API reference, development, configuration, the ADRs, the architecture, frontend coverage, design and security.

## 2. Dependencies

### Backend (`backend/requirements.txt`)
- **Runtime**: FastAPI, Uvicorn, Pydantic 2, pydantic-settings.
- **Models**: Pydantic AI (`pydantic-ai-slim` with the openai, groq, anthropic and google extras) and the `openai` SDK (ADR-032).
- **Persistence**: SQLAlchemy, Alembic, psycopg (psycopg2 for the desktop's PostgreSQL), pgvector (PostgreSQL 16+ with the `vector` extension).
- **Event bus and cache**: Redis (in process in the desktop app).
- **Memory and documents**: the sentence-transformers MiniLM model on ONNX Runtime, without torch (ADR-039); pypdf. Word, Excel and PowerPoint are read with the standard library (ADR-070); OCR uses the Tesseract program when it is installed (ADR-071).
- **Web and tools**: duckduckgo-search, BeautifulSoup, mcp; Playwright in `requirements-browser.txt`, in the Docker image only with `AEHUB_BROWSER=1` (ADR-039).
- **Voice**: faster-whisper, Piper.
- **Home**: paho-mqtt.
- **Observability**: OpenTelemetry, prometheus-client.
- **Quality** (`backend/requirements-dev.txt`, outside the image): Ruff, pytest, pytest-asyncio, pytest-cov, mypy and the type stubs it needs (ADR-084), Schemathesis (ADR-058). CI also runs bandit, pip-audit, Trivy and TruffleHog.

### Frontend (`frontend/package.json`)
- **Core**: Next.js 16, React 19, TypeScript. The React Compiler is installed but off.
- **Style**: Tailwind CSS 4, local fonts from `@fontsource`.
- **Wake word**: onnxruntime-web.
- **Tests and lint**: Vitest with coverage, Testing Library, jsdom, axe-core, ESLint, Prettier; `openapi-typescript` for the API types.

## 3. Code health
In CI, on every push and pull request (`.github/workflows/ci.yml`, which calls `ci-linux.yml`, `ci-docker.yml` and `ci-windows.yml`, and the installer workflows `desktop-windows.yml`, `desktop-linux.yml` and `desktop-publish.yml`; the test checks are named `linux / test`, `docker / images`, `windows / launcher` and `windows / backend`):
- **`linux / test`** (`build-and-test`, Linux):
  - pip-audit, bandit, the pinned embedding model;
  - `ruff check` with BLE001: an `except Exception` needs a reason and a log line;
  - `mypy` in strict mode, with no error (ADR-084);
  - the source headers and the frontend file sizes;
  - pytest with at least 85% coverage, with PostgreSQL, Tesseract and a real MQTT broker; it includes the frontend coverage index, the API surface and the layering of the modules (ADR-081);
  - the prompt-injection gate;
  - the API schema, the generated frontend types and `docs/developers/api.md` match the backend;
  - ESLint, Prettier, Vitest with at least 75% coverage, `npm audit`;
  - both frontend builds, the frontend's weight and Lighthouse;
  - the guide's screenshots;
  - the browser smoke test (Playwright);
  - Trivy and TruffleHog;
  - the four offline gates: evals, retrieval, tool choice, performance.
- **`docker / images`** (`docker-images`): the Compose file, both images, a migration from inside the backend image, the skills loaded in the image, no torch in it, the browser skill, code through the sandbox service, the frontend image started.
- **`windows / backend`** (`backend-windows`): the backend tests and every test of `tests/desktop/` on Windows.
- **`windows / launcher`** (`windows-launcher`): `start.ps1` in Windows PowerShell and PowerShell 7.
- **`installer / windows`** and **`installer / linux`** (`desktop-windows.yml`, `desktop-linux.yml`): the Windows installer, and the Fedora RPM with the Ubuntu `.deb` in one job, built and smoke-tested on version tags, by hand, or on a pull request with the `desktop-build` label (`desktop-build-label.yml`).
- **`tested`**: on a version tag, instead of the four test jobs, a check that they succeeded on that commit on main (`scripts/ci_tested.py`).
- **`publish / manifest`** and **`publish / release`** (`desktop-publish.yml`): on a version tag, the signed `latest.json` for the updater and the GitHub Release.

Other workflows:
- `release.yml` cuts a release every day when something that ships changed and main is green (ADR-090);
- `desktop-build-label.yml` builds the installers on a pull request labelled `desktop-build`;
- `live-check.yml` runs a dozen eval cases on real models once a week through OpenRouter;
- `train-aurora.yml` trains the wake word, by hand from the Actions tab.

## History
The M0 baseline described a prototype with:
- a LangGraph, LangChain and LiteLLM loop;
- Groq as the only model;
- Celery and the proactive scheduler;
- Edge-TTS and Silero-VAD for the voice.

Each was replaced:
- by the native engine (M1–M3, ADR-018);
- by the V1 surface without Celery (M10, ADR-019);
- by local voice with faster-whisper and Piper (ADR-021);
- by Pydantic AI as the model layer (P1, ADR-032).
