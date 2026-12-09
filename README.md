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
    N --> R{What is it?}
    R -- "/command" --> S[Runs at once]
    R -- "yes or no to<br/>a waiting approval" --> D[Decides it]
    R -- "instant command:<br/>open an app, a light, a timer" --> G
    R -- "anything else" --> E[A.U.R.O.R.A. engine:<br/>triage, context, memory]
    M[(Models per role:<br/>OpenAI, Anthropic, Gemini,<br/>Groq, OpenRouter, local)] <--> E
    E -- "proposes a tool call" --> G[Tool Gateway:<br/>policy, guardrails, budget,<br/>approval, audit]
    G -. "HIGH risk: waits for your yes" .-> N
    G --> T[Tools: files, web, documents,<br/>home, Google, MCP, sandbox]
    T -- "result, compacted,<br/>marked untrusted" --> E
    T -- "instant: done" --> N
    E -- "answer" --> C{Critic:<br/>another model}
    C -- "rejected, with feedback:<br/>a new attempt" --> E
    C -- "accepted<br/>(simple answers skip it)" --> N
```

- **The model proposes, the engine decides.** Every tool call goes through the Tool Gateway: policy, guardrails, schema, idempotency, budget, approval and a hash-chained audit. HIGH-risk actions (a shell command, unlocking a door) wait for your approval.
- **Runs are durable.** A run waiting for approval resumes with the same ID from PostgreSQL. Startup closes runs interrupted during active work so it cannot replay an action whose outcome is uncertain.
- **Any model, per role.** Architect, Research, Critic, Fast Worker and Triage each have a chain of models with fallbacks. Providers: OpenAI, OpenRouter, a local server (Ollama, LM Studio), Groq, Anthropic and Google Gemini, through Pydantic AI (ADR-032). The Critic never uses the same model as a worker.
- **Your ChatGPT plan instead of a key.** Continue with ChatGPT on SETTINGS, and the plan's models run the roles you choose, at no cost per token. When the plan's five-hour or weekly limit is reached, runs move to the next model of the chain, and SETTINGS says so with a link to ChatGPT's usage page (ADR-092). Claude subscriptions cannot be used by other apps under Anthropic's terms: Claude takes an API key.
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
- **Open it from another computer.** The Docker install and the desktop app can be reached from your other computers through an encrypted Tailcat tunnel, with the normal login ([installation](docs/user/installation.md#open-your-docker-installation-from-another-computer-with-tailcat), ADR-089).
- **Reminders and approvals that wait for you.** Timers, reminders and pending approvals stay in an inbox in PostgreSQL until each device has received them, also after a restart; external clients read it through the versioned `/api/v1` API (ADR-089).
- **Updates by themselves.** The Windows and Fedora apps check GitHub Releases at start and install a signed update after your yes. A new release is cut automatically when something that ships has changed: a patch for fixes, a minor for new things (ADR-090).
- **Accessible.** Every control works with the keyboard and has a name for screen readers, the text colors meet WCAG AA contrast, and an automatic check (axe-core) runs in CI (ADR-045).
- **An interface for everything.** The Nucleo (home) and the Control Plane cover every route and setting of the backend (`docs/coverage/frontend-coverage.md`). They are in English by default, or in Italian (Settings → Language, or ask Aurora); the voice keeps the language of the voice you choose, and a notice says when the two differ (ADR-034).

It is not a multi-user service: there is one owner, and every port listens on `127.0.0.1`.

| | |
|---|---|
| ![TOOLS: every tool with its risk, and the skill index](docs/images/tools.jpg) | ![RUNS: the running runs, the month's budget and the history](docs/images/runs.jpg) |
| **TOOLS**: every tool with its risk; any of them can be switched off | **RUNS**: what is running, what it costs, the history |
| ![SECURITY: the audit chain and what counts as external content](docs/images/security.jpg) | ![SYSTEM: the owner's other devices, each revocable](docs/images/system.jpg) |
| **SECURITY**: the hash-chained audit, checked | **SYSTEM**: your other devices, the access key, backups |

More of the pages, with what to do on each, in the [guide](docs/user/guide.md).

The engine is described in [`docs/architecture/AEHUB_ENGINE_V1.md`](docs/architecture/AEHUB_ENGINE_V1.md), the decisions in [`docs/adr/`](docs/adr), and the repository in [`docs/architecture/inventory.md`](docs/architecture/inventory.md).

---

# Installation

Download the installer for your system from the [latest release](https://github.com/AeSoul0/-Hub/releases/latest):

| System | File |
|---|---|
| Windows (x64) | `AEHub_<version>_x64-setup.exe`: run it |
| Fedora 43 and later (x86-64) | `AEHub-<version>-1.x86_64.rpm`: `sudo dnf install ./AEHub-*.rpm` |

After the install, open ÆHub: the first start takes you through the **first run** (language, a model key, folders and voice). You need a key for at least one model provider, or a local server such as Ollama.

![The first run: the language and the model providers' keys](docs/images/first-run.jpg)

Docker, GitHub Codespaces and development from source: [docs/user/installation.md](docs/user/installation.md).

---

# Documentation

The index of everything is [docs/README.md](docs/README.md).

| Read | For |
| --- | --- |
| [docs/user/guide.md](docs/user/guide.md) | **Everyday use**: what to say to Aurora, approvals, folders, voice, the history |
| [docs/user/installation.md](docs/user/installation.md) | Every way to install: the desktop app, Docker, Codespaces, from source; remote access and security notes |
| [docs/developers/usage.md](docs/developers/usage.md) | The API for developers: requests, documents, Python client, voice, home, slash commands, the `/api/v1` client API |
| [docs/architecture/overview.md](docs/architecture/overview.md) | How ÆHub is built: components, repository, memory and RAG, subagents, observability, security |
| [docs/architecture/AEHUB_ENGINE_V1.md](docs/architecture/AEHUB_ENGINE_V1.md) | The A.U.R.O.R.A. engine in detail |
| [docs/developers/development.md](docs/developers/development.md) | Contributing: schema changes, code quality, tests, agent evaluations and releases |
| [docs/developers/release-acceptance.md](docs/developers/release-acceptance.md) | The checks an installed release passes: remote access, restart, device revocation |
| [docs/user/configuration.md](docs/user/configuration.md) | Every setting and environment variable |
| [docs/coverage/frontend-coverage.md](docs/coverage/frontend-coverage.md) | Where every backend feature is in the interface |
| [docs/adr/](docs/adr) | The decisions, one record each |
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
