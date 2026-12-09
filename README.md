# ÆHub — AeSoul Digital Hub

> A personal, local-first agent operating system: one owner, one machine, an agent that uses real tools under explicit rules — approvals, budgets, audit — with long-term memory, voice and home control.

[![Backend](https://img.shields.io/badge/backend-FastAPI-009688?logo=fastapi)](https://fastapi.tiangolo.com/)
[![Frontend](https://img.shields.io/badge/frontend-Next.js%2016-000000?logo=next.js)](https://nextjs.org/)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python)](https://www.python.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.x-3178C6?logo=typescript)](https://www.typescriptlang.org/)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker)](https://www.docker.com/)

## Overview

![The Nucleo: Aurora's sphere, the conversation on the left, the engine's events and runs on the right](docs/images/nucleo.jpg)

ÆHub runs on your own computer, for one person. You give it a task by text or voice; its engine, **A.U.R.O.R.A.**, asks a model what to do, runs the tools the model proposes through one gateway, has an independent Critic check the answer, and shows every step live.

```mermaid
flowchart LR
    U[You: text or voice] --> N[Nucleo]
    N --> I{Instant command?}
    I -- yes --> G
    I -- no --> E[A.U.R.O.R.A. engine]
    E -- "proposes a tool call" --> G[Tool Gateway:<br/>policy, guardrails, approval,<br/>budget, audit]
    G --> T[Tools: files, web, documents,<br/>home, Google, MCP, sandbox]
    T -- "result, compacted,<br/>marked untrusted" --> E
    E --> C[Critic checks the answer]
    C --> N
    M[(Models per role:<br/>OpenAI, Anthropic, Gemini,<br/>Groq, OpenRouter, local)] <--> E
```

- **The model proposes, the engine decides.** Every tool call goes through the Tool Gateway: policy, guardrails, schema, idempotency, budget, approval and a hash-chained audit. HIGH-risk actions (a shell command, unlocking a door) wait for your approval.
- **Runs are durable.** A run waiting for approval resumes with the same ID from PostgreSQL. Startup closes runs interrupted during active work so it cannot replay an action whose outcome is uncertain.
- **Any model, per role.** Architect, Research, Critic, Fast Worker and Triage each have a chain of models with fallbacks. Providers: OpenAI, OpenRouter, a local server (Ollama, LM Studio), Groq, Anthropic and Google Gemini, through Pydantic AI (ADR-032). The Critic never uses the same model as a worker.
- **Limits you set.** Cost per run and per month, active time, failed tool calls, subagents and modified files; a stop button for one run or for all of them.
- **Memory and documents.** Facts, preferences and rules across sessions; search over the documents of your working folder, with cited sources. Content from the web, files or MCP is untrusted: it never becomes a rule, and after reading it every HIGH-risk action needs an approval.
- **Voice and home.** Speech recognition and synthesis run on this machine (faster-whisper, Piper); lights and locks through your MQTT broker.
- **Your files, where you say.** The agents list, find, read, write and move files in the working folder and in the folders you add on TOOLS; replacing or deleting a file waits for your approval. ÆHub's own files, hidden files (`.ssh`, `.env`) and AppData stay out of reach (ADR-036).
- **Answers as they are written.** In the Nucleo the answer appears while the model writes it, marked as a draft until the Critic accepts it; the accepted answer is then spoken sentence by sentence, the next one prepared while one plays (ADR-040).
- **Hands-free.** Choose a wake word on the VOICE page ("Hey Jarvis", "Alexa", "Hey Mycroft", or your own "Aurora" model): the Nucleo listens for it in the page, then records the command until you stop speaking. No audio is recorded or sent anywhere before the word (ADR-041).
- **A memory that follows the conversation.**
  - **Follow-ups:** every command sees the last turns of the conversation, so "and tomorrow?" knows what came before.
  - **Long conversations:** their oldest turns become one summary.
  - **Documents:** search with cited sources covers the working folder and the folders you give the agents.
  - **Italian:** a multilingual embedding model, better for Italian, can be chosen on MEMORY (ADR-042).
- **Everyday commands at once.**
  - "Alza il volume", "pausa", "blocca lo schermo", "fai uno screenshot", "timer di 5 minuti" and "ricordami alle 18 di chiamare Marco" run without the model.
  - A reminder rings in the Nucleo and, with the page in the background, as a notification.
  - The agents can also search inside your text files and PDFs, and read PDFs (ADR-043).
- **Your Google Calendar and Gmail.** Connect your own Google account on TOOLS: the agents read your events and mail, create events, and send an email only after your yes. The token stays in the keyring or in a secret, never in a file (ADR-046).
- **Long tasks in steps.** For a task with several things to do, the agent first writes a plan and marks each step as it works; the Nucleo shows the plan with the state of every step. The plan is saved with the run: after an approval, a retry or a restart the run goes on from the step it reached (ADR-047).
- **Deleting is undoable.**
  - What the agents delete goes to ÆHub's trash, out of their reach, and can be restored from TOOLS for 30 days.
  - By voice, deleting or overwriting needs "sì, elimina" / "sì, sovrascrivi", not a plain yes (ADR-044).
- **Past conversations.** The Nucleo's HISTORY tab lists your conversations, searches their commands and answers, and opens one to go on with it: the agents remember that conversation, not the others; "New conversation" starts from nothing (ADR-045).
- **Approvals that reach you.** A run that waits for you asks one short question ("May I delete old.txt? Yes or no."); a plain "yes" or "no", spoken or typed, decides it and Aurora answers in a word. A system notification and the tab title tell you when a request waits and ÆHub is not in front (ADR-037).
- **Instant commands.** "Open Spotify", "open the downloads folder", "accendi la luce della cucina": simple commands run at once through the Tool Gateway, without the model, in milliseconds. The apps are the ones you list in Settings → Apps; anything else goes to the engine (ADR-035).
- **Fewer tokens, the same facts.** Requests ask the provider to cache their stable part (read back at about a tenth of the price); tool and terminal output loses colour codes, progress bars and repeated lines but keeps every error; Aurora writes short, with code, numbers and errors exact; the reasoning effort can be `auto`, per role and step; and each model's context window bounds what it is sent, with the conversation tidied up after a task that filled 60% of it. RUNS → EFFICIENCY shows what it saved (ADR-087).
- **Voice on or off.** A switch beside the microphone: off, the same engine answers in writing only, the whole answer formatted as markdown and streaming as it is written (ADR-087).
- **MCP servers, with sign-in.** Tools from allowed MCP servers, with bounded answers and checked schemas; a server that wants OAuth is signed into from TOOLS, and its tokens stay in the keyring (ADR-033, ADR-085, ADR-086).
- **Your other devices.** Add a phone or a laptop on SYSTEM (**Add device**): each gets its own key, shown once, and can be revoked alone, which closes its sessions. A device acts as you but cannot add devices, rotate the access key or touch backups; adding, revoking and every sign-in are audited (ADR-089).
- **Open it from another computer.** The Docker install and the desktop app can be reached from your other computers through an encrypted Tailcat tunnel, with the normal login ([installation](docs/installation.md#open-your-docker-installation-from-another-computer-with-tailcat), ADR-089).
- **Reminders and approvals that wait for you.** Timers, reminders and pending approvals stay in an inbox in PostgreSQL until each device has received them, also after a restart; external clients read it through the versioned `/api/v1` API (ADR-089).
- **Updates by themselves.** The Windows and Fedora apps check GitHub Releases at start and install a signed update after your yes. A new release is cut automatically when something that ships has changed: a patch for fixes, a minor for new things (ADR-090).
- **Accessible.** Every control works with the keyboard and has a name for screen readers, the text colors meet WCAG AA contrast, and an automatic check (axe-core) runs in CI (ADR-045).
- **An interface for everything.** The Nucleo (home) and the Control Plane cover every route and setting of the backend (`docs/frontend-coverage.md`). They are in English by default, or in Italian (Settings → Language, or ask Aurora); the voice keeps the language of the voice you choose, and a notice says when the two differ (ADR-034).

It is not a multi-user service: there is one owner, and every port listens on `127.0.0.1`.

| | |
|---|---|
| ![TOOLS: every tool with its risk, and the skill index](docs/images/tools.jpg) | ![RUNS: the running runs, the month's budget and the history](docs/images/runs.jpg) |
| **TOOLS**: every tool with its risk; any of them can be switched off | **RUNS**: what is running, what it costs, the history |
| ![SECURITY: the audit chain and what counts as external content](docs/images/security.jpg) | ![SYSTEM: the owner's other devices, each revocable](docs/images/system.jpg) |
| **SECURITY**: the hash-chained audit, checked | **SYSTEM**: your other devices, the access key, backups |

More of the pages, with what to do on each, in the [guide](docs/guide.md).

The engine is described in [`docs/architecture/AEHUB_ENGINE_V1.md`](docs/architecture/AEHUB_ENGINE_V1.md), the decisions in [`docs/adr/`](docs/adr/), and the repository in [`docs/architecture/inventory.md`](docs/architecture/inventory.md).

---

# Installation

## Prerequisites

Recommended development environment:

* Python 3.12 (the version of the backend image and of CI)
* Node.js compatible with the project's Next.js version
* npm
* Docker
* Docker Compose
* Git

A key for at least one model provider (OpenAI, OpenRouter, Groq, Anthropic or Gemini), or a local OpenAI-compatible server such as Ollama.

### Clone the repository

```bash
git clone https://github.com/AeSoul0/-Hub.git
cd -Hub
```

## Try it in GitHub Codespaces (nothing to install)

ÆHub runs in a codespace, a Linux machine of GitHub opened from the browser, and you use it at a private HTTPS address that only your GitHub account can open (the microphone works there too).

1. On the repository page: **Code → Codespaces → Create codespace on main** (2 cores and 8 GB are enough).
2. When it is created, GitHub asks for the secrets listed in `.devcontainer/devcontainer.json`: put at least one model key (for example `OPENAI_API_KEY`). `AEHUB_SECRET_KEY` is the key you log in with; left empty, one is made for you. You can add or change them later in GitHub → Settings → Codespaces → Secrets, then restart the codespace.
3. The first start installs PostgreSQL with pgvector, the backend and the pages (a few minutes), then starts ÆHub and opens port 3002 in the browser. Log in with the key shown by:

```bash
bash scripts/codespace.sh key
```

The models of each role are chosen at start from the keys you gave, reading each provider's own model list (`scripts/codespace_models.py`):

- **Anthropic and Gemini:** Claude Opus plans, Gemini Pro researches, Claude Haiku and Gemini Flash-Lite do the quick jobs; the Critic is Gemini Flash, so another family checks Claude's answers, with Claude Sonnet as its fallback. Each role falls back on the other provider.
- **Only one of them:** the same split inside it (with Claude alone, Opus plans and Sonnet is the Critic; with Gemini alone, Flash is the Critic).
- **Only OpenRouter:** its free models that can call tools, the largest first, with a different one as the Critic. Free models have tight daily limits.
- **No key, or the `AEHUB_USE_OLLAMA=1` secret:** Ollama runs open models on the codespace's own CPU.
  - **Models:** Qwen 2.5 3B (`qwen2.5:3b`) does the work and Llama 3.2 3B (`llama3.2:3b`) is the Critic. Change them with `AEHUB_OLLAMA_MODEL` and `AEHUB_OLLAMA_CRITIC`.
  - **First start:** the models are downloaded once, about 4 GB.
  - **Cost and limits:** no account, no key, no daily limit.
  - **Speed:** slow. On 2 cores a command takes minutes, so the timeouts are raised. A 4-core machine (Code → Codespaces → ⋯ → Change machine type) is about twice as fast. Small models also use tools less reliably.

What you save in SETTINGS wins over this choice.

Other commands: `bash scripts/codespace.sh start` (again, after a stop), `stop`, `status`, `logs`, and `build` after changing the frontend. Keys stay in the codespace's secrets, data in `~/.aehub`.

In a codespace ÆHub is on GitHub's machine, not on your PC: opening your apps and your folders, and the home devices on your network, do not reach your computer. Free accounts have a monthly allowance of codespace hours; stop the codespace when you are done.

## Option A — Docker Compose

The repository includes services for:

* backend;
* frontend;
* PostgreSQL;
* Redis.

### First run (about ten minutes)

```bash
python scripts/aehub.py setup    # or: make setup
python scripts/aehub.py up       # or: make up
```

Then open http://localhost:3000/control-plane, sign in with the key printed by `python scripts/aehub.py login-key`, and follow the first-run setup, three steps: the model (key, Worker and a different Critic), the folders, the voice with a final check. Prices, budget and the models of each role start from their defaults. Everything can be changed later in **Settings** without a restart.

![The first run: the language and the model providers' keys](docs/images/first-run.jpg)

The launcher (`scripts/aehub.py`, Python standard library only) keeps every secret in the **OS keyring** — Windows Credential Manager, macOS Keychain or the Linux Secret Service — never in a file:

| Command | What it does |
| --- | --- |
| `setup` | Creates the database password (`.env`) and the Control Plane login key; asks for the provider keys (hidden input) and the agent's working folder; moves any key found in `backend/.env` into the keyring and removes it from the file. |
| `up` / `down` | Starts / stops the stack. `up` reads the keys from the keyring and hands them to `docker compose` through its process environment; `docker-compose.yaml` passes them to the backend container. |
| `secrets` | Which keys are set (never their values). |
| `login-key` | Prints the Control Plane login key. |
| `perf` | RAM, CPU and response times of the running stack: ÆHub's own times measured on this PC, each container's memory, and the real commands' times against their promises. Sends nothing to a model (Z9, ADR-076). |

On Windows the launcher talks to Credential Manager directly. Elsewhere it needs the `keyring` package (`pip install keyring`), which it also prefers on Windows when installed; both read the same entries (service `aehub`).

**On Windows, with a double click:** open `AEHub.cmd` in the repository folder. It starts Docker Desktop if it is not running, runs `setup` on the first start (keys to Credential Manager, working folder) and `up` afterwards, waits until ÆHub answers and opens it in the browser (the first time on the setup page). It also puts an **ÆHub** icon on the desktop, so the next start is one double click there. `AEHub.cmd -Stop` (or `.\start.ps1 -Stop`) stops it; `-NoBrowser` and `-NoShortcut` skip the browser and the icon. Docker Desktop and Python 3 must be installed.

**The browser skill** (reading web pages with Chromium) needs Chromium in the backend image, which by default leaves it out to stay small. To add it, put `AEHUB_BROWSER=1` in the root `.env` and rebuild with `docker compose build backend`; web search works either way (ADR-039).

Keys passed by the launcher win over `backend/.env`, which now holds only non-secret settings. Running `docker compose up` by hand starts the backend without keys (it exits without a login key); put them in your shell environment or use the launcher.

### One-command demo

```bash
make demo
```

`make demo` (or `python scripts/demo.py`, which needs only the Python standard library) runs the whole loop on a clean machine:

1. through the launcher, creates the database password and the login key, and asks once (without echo) for the model API key, which goes to the OS keyring;
2. starts PostgreSQL, Redis, backend and frontend with Docker Compose and waits for `/health`;
3. if the Worker and Critic models are not configured, asks for them and saves them through the Settings API. It then asks the agent to move a disposable file to the ÆHub trash, which stops for approval.
4. waits while you approve or deny it from http://localhost:3000;
5. prints the outcome and its cost.

The backend container builds its `POSTGRES_URL` from `POSTGRES_PASSWORD` in the root `.env`, so the password lives in one place; the database is reachable only on this machine. The agent's working folder (`./workspace`, or the one chosen with `setup`, stored as `AEHUB_WORKSPACE_DIR` in `.env`) is mounted into the backend container.

The current Compose configuration maps:

```text
Frontend  → http://localhost:3000
Backend   → http://localhost:3002
```

PostgreSQL and Redis are available on the internal Compose network.

**Healthcheck**: The backend service includes a Docker `HEALTHCHECK` that probes `http://localhost:3002/health` every 30 seconds. This ensures the container is marked unhealthy if the API does not respond.

Other ways (local development, the desktop app) and the configuration: [docs/installation.md](docs/installation.md).

---

# Documentation

| Read | For |
| --- | --- |
| [docs/guide.md](docs/guide.md) | **Everyday use**: what to say to Aurora, approvals, folders, voice, the history |
| [docs/installation.md](docs/installation.md) | Local development, Windows and Fedora desktop apps, configuration and security notes |
| [docs/usage.md](docs/usage.md) | The API for developers: requests, documents, Python client, voice, home, slash commands, the `/api/v1` client API |
| [docs/architecture/overview.md](docs/architecture/overview.md) | How ÆHub is built: components, repository, memory and RAG, subagents, observability, security |
| [docs/architecture/AEHUB_ENGINE_V1.md](docs/architecture/AEHUB_ENGINE_V1.md) | The A.U.R.O.R.A. engine in detail |
| [docs/development.md](docs/development.md) | Contributing: schema changes, code quality, tests, agent evaluations and releases |
| [docs/release-acceptance.md](docs/release-acceptance.md) | The checks an installed release passes: remote access, restart, device revocation |
| [docs/configuration.md](docs/configuration.md) | Every setting and environment variable |
| [docs/frontend-coverage.md](docs/frontend-coverage.md) | Where every backend feature is in the interface |
| [docs/adr/](docs/adr/) | The decisions, one record each |
| [docs/security/threat-model.md](docs/security/threat-model.md) | The threat model, with every boundary and where it is tested |
| [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md) | How a change is made, and how to report a security problem |

---

# License

All rights reserved: see [LICENSE](LICENSE). ÆHub is not open source; using, copying, modifying or redistributing it needs the owner's written permission. The third-party components keep their own licenses.

---

# Acknowledgements

ÆHub is built on open-source projects, among them [Python](https://www.python.org/), [FastAPI](https://fastapi.tiangolo.com/), [Pydantic AI](https://ai.pydantic.dev/), [Next.js](https://nextjs.org/), [React](https://react.dev/), [PostgreSQL](https://www.postgresql.org/) and [pgvector](https://github.com/pgvector/pgvector), [Alembic](https://alembic.sqlalchemy.org/), [Redis](https://redis.io/), [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Piper](https://github.com/rhasspy/piper), [ONNX Runtime](https://onnxruntime.ai/) with the [sentence-transformers](https://www.sbert.net/) MiniLM model, [Playwright](https://playwright.dev/), [Tauri](https://tauri.app/), [MCP](https://modelcontextprotocol.io/) and [Docker](https://www.docker.com/).

---

**© 2026 Samuele (AeSoul0). All rights reserved.**
