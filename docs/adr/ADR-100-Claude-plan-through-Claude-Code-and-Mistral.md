# ADR-100: The owner's Claude plan through Claude Code, and Mistral

## Status
**Accepted** (2026-12-14). Requested by the owner: use the monthly Claude subscription in Aurora within the plan's limits, the way T3 Code does, and add Mistral. ÆHub is for the owner's own use, not distributed. This ADR replaces the part of ADR-092 that kept Claude on an API key only.

## Context
- **What Anthropic allows.** Anthropic's [legal and compliance page](https://code.claude.com/docs/en/legal-and-compliance) lets a person sign in to the unmodified Claude Code program with their own Claude plan. It forbids third-party apps to:
  - offer the Claude.ai login;
  - read or keep its credentials;
  - send requests with those credentials themselves.

  Anthropic's Help Center says that `claude -p` and the Agent SDK, used with a plan's login, count toward that plan's limits.
- **How T3 Code does it.** T3 Code (MIT) drives the `claude` program that the user installed, through the Agent SDK:
  - the login is the program's own, `claude auth login`;
  - T3 Code never sees a token;
  - it finds the program where the user's installer put it;
  - it clears the variables of a Claude Code session that may have started it, and names itself as the entrypoint.
- **Why not the SDK package.** The Python `claude-agent-sdk` package bundles its own 292 MB copy of the program. ÆHub ships no copy: it runs the one the owner installed, as T3 Code does.
- **What the program gives.** Verified with Claude Code 2.1.346 against a fake Anthropic API:
  - `claude -p --input-format stream-json --output-format stream-json` takes one user message (text and images) and streams events;
  - text arrives as `text_delta` events;
  - tool calls arrive as `assistant` events;
  - the plan's windows arrive as `rate_limit_event`: `five_hour` and `seven_day`, used share and reset time;
  - the run ends with a `result` line carrying usage or an error (`api_error_status` 401, 429…).
  - MCP tools are offered as `mcp__<server>__<tool>`. Without anyone to answer the permission prompt (`--permission-prompts none`), every call is refused, so the call is reported but never run.
- **Mistral.** Mistral's API takes a key from AI Studio. Pydantic AI 2.77 has `MistralModel` (the `mistral` extra, `mistralai` 3.x). Mistral offers no subscription sign-in for third-party apps.

## Decision

### A provider, `claude_code`
- **Routing.** A role's chain can name `claude_code:<model>`, with the models Claude Code accepts as aliases: `haiku`, `sonnet`, `opus`. If Claude Code is missing, signed out, or refuses a turn, the chain moves to its next model.
- **The program.** ÆHub looks for it in this order:
  1. `AEHUB_CLAUDE_CODE_PATH`, read from the environment only, so no saved setting can name a program to run;
  2. `claude` on PATH;
  3. its installers' folders: `~/.local/bin`, `~/.claude/local`, Homebrew, `/usr/local/bin`; on Windows `%USERPROFILE%\.local\bin` and npm's `%APPDATA%\npm`.

  The folders follow T3 Code, because an app opened from the Dock or the Start menu lacks the shell's PATH.
- **One turn, one process.** Each model turn of a run is one `claude -p`:
  - the input is the turn's messages written out as one user message, with images as image blocks, and the system prompt comes from a file;
  - no built-in tool (`--tools ""`), no settings, skills or CLAUDE.md of the computer (`--setting-sources ""`, `--disable-slash-commands`), one turn (`--max-turns 1`);
  - nothing is kept on disk, and the session has a fixed name (`--no-session-persistence`, `--name`). Without the fixed name, Claude Code spends one more request of the plan per turn naming the session;
  - it runs in an empty temporary folder, which is deleted after the turn.
- **Tools.** A small MCP server of ÆHub (`claude_code_tools.py`, standard library only, started as `python -I` by its path) lists the run's tools to Claude Code. The calls are read from the output and go through the Tool Gateway like every other provider's: policy, approvals, budget and audit. Claude Code never runs them.
- **The environment.** The process gets the owner's environment except:
  - `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN`, which would bill a key instead of the plan;
  - the variables of an outer Claude Code session (T3 Code's list).

  `CLAUDE_CODE_ENTRYPOINT=aehub` names the app.
- **The sign-in.** ÆHub never reads, stores or passes Claude credentials.
  - SETTINGS → Claude plan asks `claude --version` and `claude auth status --json`, whose answer holds no secret. The answer is cached for 30 seconds.
  - **Sign in** opens a terminal on the owner's computer that runs `claude auth login --claudeai`. On macOS this is Terminal; on Windows, `cmd`; on Linux, the first of `x-terminal-emulator`, GNOME Terminal, Konsole, Xfce Terminal, kitty, Alacritty and xterm. The arguments are a list and no shell is involved.
  - The terminal opens only for the owner, and only when the API is reached on 127.0.0.1. Otherwise, or when no terminal is found, the card shows the command to type.
  - The card asks again every four seconds for three minutes, so it changes by itself when the sign-in is done.
- **A plan, not a key.** A sign-in counts as the plan unless its method names a key, the Console, Bedrock, Vertex or Foundry. The card says when Claude Code is signed in with something billed per token.
- **Limits and price.**
  - The windows Claude Code reports go to SETTINGS: to the card, and to Limits per provider (ADR-099). Until a turn has reported them, the card says "not available", with claude.ai's usage page.
  - A 429 or a rejected window is shown as the plan's limit.
  - Usage is recorded as `claude_code:<model>` with cost 0, like the ChatGPT plan.
- **The configuration check** names `claude_code_missing` when a role uses the plan and the program is not found. It names `claude_code_signed_out` when the last check saw it signed out. The check never runs the program itself.

### A provider, `mistral`
- `MISTRAL_API_KEY` is kept in the keyring. `MISTRAL_BASE_URL` can point elsewhere (default `https://api.mistral.ai`).
- The adapter builds `MistralModel` on `MistralProvider`.
- The role editor lists Mistral's chat models that can call tools (`GET /v1/models`, `completion_chat` and `function_calling`).
- Mistral has no official endpoint for the credit left, so Limits per provider says "not available".

## Consequences
- The owner's Claude plan answers Aurora within its limits, shared with Claude's other apps. ÆHub's own Anthropic key, if set, stays for the `anthropic` provider only.
- Each turn starts a process. That adds about one second against an API call, and the conversation is sent again in full each turn: ÆHub rebuilds the model input every turn anyway (model_input.py).
- The approach depends on Claude Code's stream-json output. If its format changes, the turns fail and the chain moves on. The tests pin the format with a fake program.
- On Windows, a `claude.cmd` from npm runs through `cmd`. Stopping a turn that hangs ends `cmd`, and the program it started may outlive it. Claude Code's native installer gives `claude.exe`, which has no such issue.
- Anthropic's terms are the owner's to follow: the plan is used by its owner, on their computer, through Anthropic's program. A distributed product would need Anthropic's approval.

## Code from T3 Code (MIT, Copyright (c) 2026 T3 Tools Inc.)
- The installers' folders: `packages/shared/src/vendorCliInstall.ts` and `listExistingPosixCliDirs` in `packages/shared/src/shell.ts`.
- The variables of an outer session and the entrypoint: `apps/server/src/provider/Drivers/ClaudeHome.ts`.

The notice is kept at the point of use, in `backend/app/llm_config/claude_code.py`.
