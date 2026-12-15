# ADR-101: The owner's Mistral plan through Vibe

## Status
**Accepted** (2026-12-15). Requested by the owner: use the Mistral plan in Aurora through Mistral's Vibe program, the way ADR-100 uses the Claude plan through Claude Code, and give the subscription providers one section on SETTINGS ("AI subscriptions").

## Context
- **The program.** Vibe is Mistral's own CLI (verified with 2.9.4). In programmatic mode it:
  - takes the prompt with `-p` (read from **stdin** when no text follows, so no limit on the size of one argument bounds the transcript);
  - answers with `--output streaming`: one JSON message per line, OpenAI shaped (`role: assistant|tool`, `tool_calls` with `function.name` and `function.arguments`);
  - runs one turn with `--max-turns 1`; `--enabled-tools re:$^` (a pattern nothing matches) disables every tool, Vibe's own included;
  - `--trust` skips the folder prompt for this invocation only; `--workdir` names a folder.
- **The sign-in.** Vibe's own: the key in the environment (`MISTRAL_API_KEY` by default) or in its own configuration (`~/.vibe/config.toml`). Unlike Claude Code, the key in the environment **is** a sign-in, so ÆHub passes the environment as it is instead of dropping the key. ÆHub only checks that a key seems to be there, never reads one.
- **What the program does not give.** No window of the plan's limits in the streaming output, and Mistral offers apps no endpoint to read what is left (ADR-099's table): a `vibe` line on SETTINGS has no windows; the turns cost the plan, recorded as `vibe:<model>` at price 0.
- **The CLI was verified against its source** (`vibe/core/output_formatters.py`): `StreamingJsonOutputFormatter` writes one `LLMMessage` per line.

## Decision
### A provider, `vibe`
- **Routing.** A role's chain can name `vibe:default` (the model Vibe's own configuration names). If Vibe is missing, has no key, or refuses a turn, the chain moves to its next model. No-retry streaming, like Claude Code: a turn is one process.
- **The program.** ÆHub looks for it in this order: `AEHUB_VIBE_PATH` (environment only, so no saved setting can name a program to run), `vibe` on PATH, then the installers' folders (`~/.local/bin`, `/usr/local/bin`; on Windows `%USERPROFILE%\.local\bin` and `%APPDATA%\Roaming\Python\Scripts`). ÆHub ships no copy.
- **One turn, one process** (`app/agent_engine/adapters/vibe.py`): `vibe -p --output streaming --max-turns 1 --enabled-tools re:$^ --workdir <empty temp folder> --trust`, the prompt on stdin, an empty temporary folder deleted after the turn, killed when the turn times out. The input is the turn's messages written out as one text transcript (the system prompt at the head, `[user]`/`[you]`/tool results; Vibe takes no system prompt and no images in programmatic mode: an image is named, not passed). Text arrives as `assistant` lines, streamed word by word; a tool call (from the owner's own Vibe configuration) is read, deduplicated by id, and reported - it went to Vibe, never to ÆHub's Tool Gateway, so `vibe` belongs where no tool is needed.
- **Refusals.** The stderr, cut, says why: no key → `signed_out` (and the next look asks Vibe again), a limit → `limit`, else `error`; each is remembered as the card's last refusal, like ADR-100's.
- **Status** (`app/llm_config/vibe.py`): `vibe --version` for installed and version, `configured_key()` (the variable is set, or `~/.vibe/config.toml` exists) for the sign-in, cached 30 seconds. `vibe_missing` and `vibe_signed_out` enter the configuration check, `provider_limits` lists Vibe as a plan, the context window is the cloud default (128k).
- **SETTINGS** (`app/api/vibe.py`): `GET /api/models/vibe` and `POST /api/models/vibe/login`, which opens a terminal with `vibe --setup` on the owner's computer, else shows the command - the same shapes and rules as ADR-100's Claude Code router.
- **The UI.** A **VibeCard** on SETTINGS, mirroring ClaudeCodeCard, inside the new **"AI subscriptions"** section next to the ChatGPT plan (ADR-092), a Gemini-plan card not supported yet, and the Claude plan (ADR-100). The API-key section keeps the keys of the pay-as-you-go providers; the keys of the tools and the home devices (Google OAuth, MCP tokens, MQTT) are no longer asked at the first start.

## Consequences
- The owner's Mistral plan answers turns of the roles that name `vibe:default`, billed to the plan, with no key of ÆHub anywhere near the credentials.
- When Mistral publishes an official way to read the plan's limits, it replaces the "no windows" answer of `provider_limits` for Vibe.
- If a turn of the owner's own Vibe configuration calls a tool, the call is reported in the run's events, but nothing runs: the role editor should keep `vibe` off the roles that need ÆHub's tools.
- **Tests**: `tests/agent_engine/test_vibe.py` (a fake `vibe` program speaking the streaming-NDJSON protocol: a turn, streamed, tool calls deduplicated, the refusals, the timeout kill, the sign-in seen without reading it, the environment passed as it is); `frontend/tests/nucleoTop.test.tsx` and the desktop tests for the new chips.
