# ADR-102: The owner's Gemini plan through Antigravity

## Status
**Accepted** (2026-12-15). Requested by the owner: use the Gemini plan in Aurora the way ADR-100 uses the Claude plan through Claude Code and ADR-101 the Mistral plan through Vibe, filling the "Gemini plan" card of the AI subscriptions section.

## Context
- **The program.** Since 18 June 2026 the Gemini plans (free, Pro, Ultra) run through Google's Antigravity: the CLI is `agy`, installed by Google's installer (`~/.local/bin/agy` on macOS/Linux/Googlebook, `%LOCALAPPDATA%\agy\bin` on Windows; verified against antigravity.google/docs/cli). In headless mode it:
  - takes the prompt with `-p` (read from **stdin** when no text follows, so no limit on the size of one argument bounds the transcript);
  - answers with `--output-format json`: **one JSON envelope** (`conversation_id`, `status` SUCCESS|ERROR|CANCELED|INTERRUPTED|INVALID|WAITING|RUNNING, `response`, `error`, `usage` with the token counts);
  - takes `--model` for this session only; an unknown name fails loud;
  - diagnostics go to **stderr**, the clean answer to stdout.
- **No tool, by design.** Headless cannot ask for an approval: a tool that would need one is soft-denied with a note on stderr, and nothing runs outside. ÆHub never passes `--dangerously-skip-permissions` (it would approve everything): the provider belongs where no ÆHub tool is needed, like `vibe`. `--disable-slash-commands` keeps the transcript text, never a command the program would expand.
- **The sign-in.** No sign-in command of its own: the owner signs in inside the interactive `agy` session (SETTINGS can open a terminal on it), and Google caches the credentials in the computer's keyring. A `GEMINI_API_KEY` the owner set is also a way the program accepts, so ÆHub passes the environment as it is and only asks whether a sign-in seems to be cached, never reads one.
- **What the program gives that Vibe does not.** `agy usage --output-format json` reports the plan's quota **without starting a conversation**: the check runs it, so SETTINGS and the limits chip (ADR-099) can show the windows. The shape is read without assuming one: a list under `models`/`windows`/`quotas` with a name and a used percentage each; what the program does not say, ÆHub does not invent.

## Decision
### A provider, `gemini_plan`
- **Routing.** A role's chain can name `gemini_plan:default` (the model Antigravity is configured with) or `gemini_plan:<model>` (passed as `--model` for the turn). If the CLI is missing, has no sign-in cached, or refuses a turn, the chain moves to its next model. No-retry streaming, like Claude Code and Vibe: a turn is one process.
- **The program.** ÆHub looks for it in this order: `AEHUB_GEMINI_PLAN_PATH` (environment only, so no saved setting can name a program to run), `agy` on PATH, then the installers' folders (`~/.local/bin`, `/usr/local/bin`; on Windows `%LOCALAPPDATA%\agy\bin`). ÆHub ships no copy.
- **One turn, one process** (`app/agent_engine/adapters/gemini_plan.py`): `agy -p --output-format json --disable-slash-commands [--model <name>]`, the prompt on stdin, an empty temporary folder deleted after the turn, killed when the turn times out. The input is the turn's messages written out as one text transcript (the system prompt at the head, `[user]`/`[you]`/tool results; headless print mode takes text only: an image is named, not passed). The envelope's `response` is the answer (streamed as one piece), its `usage` the tokens of the turn (recorded in the response usage), its `status` and `error` the refusals.
- **Refusals.** The envelope's error and stderr, cut, say why: no sign-in cached → `signed_out` (and the next look asks the program again), a limit (quota, 429, exit code 3) → `limit`, an unknown model or anything else → `error`; each is remembered as the card's last refusal, like ADR-100's.
- **Status** (`app/llm_config/gemini_plan.py`): `agy --version` for installed and version, then `agy usage --output-format json` for the sign-in (the quota answers → cached sign-in; a refusal that says authentication → signed out; anything else → unknown, which is no problem), cached 30 seconds, with the windows parsed from the quota. `gemini_plan_missing` and `gemini_plan_signed_out` enter the configuration check, `provider_limits` lists the Gemini plan as a plan, the context window is Gemini's (1,048,576).
- **SETTINGS** (`app/api/gemini_plan.py`): `GET /api/models/gemini-plan` and `POST /api/models/gemini-plan/login`, which opens a terminal with an interactive `agy` session on the owner's computer, else shows the command - the same shapes and rules as ADR-100's Claude Code router.
- **The UI.** The Gemini plan's card on SETTINGS stops being a placeholder and becomes a real one (GeminiPlanCard), mirroring VibeCard, inside the **"AI subscriptions"** section; `gemini_plan:default` joins the role editor once a sign-in is cached.
- **The terms.** Google's terms allow calling `agy` as a tool of another harness (`agy -p` headless, wrapping via Agent Client Protocol): the credentials never leave the program, and one plan is one person - the owner's own use in Aurora is the intended case.

## Consequences
- The owner's Gemini plan answers turns of the roles that name `gemini_plan:default`, billed to the plan, with no key of ÆHub anywhere near the credentials.
- The plan's windows, when the quota names them, appear on the limits chip like the other providers' (ADR-099); when they do not, the line behaves like Vibe's (last refusal only).
- If the plan's quota shape changes, the windows simply stop being read (no invented data); the sign-in check still works, since it only asks whether the quota answers.
- **Tests**: `tests/agent_engine/test_gemini_plan.py` (a fake `agy` speaking the JSON envelope and `usage --output-format json`: a turn, the named model, the tokens counted, the refusals, the timeout kill, the sign-in seen through the quota, the unreadable quota being no proof either way, the environment passed as it is).
