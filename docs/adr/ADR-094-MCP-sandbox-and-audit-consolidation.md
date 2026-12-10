# ADR-094: MCP, the desktop sandbox and the audit, consolidated

## Status
**Accepted** (2026-12-10). Requested by the owner after the 1.0.0 review: consolidate the MCP client and the sandbox before adding features. No new feature; one module split (`mcp_bridge.py` → `mcp_schema.py`).

## Context
The review named four weak points. Each was checked against the code first.

| Item of the review | What the code showed |
|---|---|
| The MCP client is the newest part and the main way in for hostile content | **Partly true.** ADR-085, 088 and 091 bound sizes, hosts and risk. Still open: (a) the `pattern` of a tool's schema is a regex the Tool Gateway's `jsonschema.validate` runs **on the event loop**, and Python's `re` has no time limit: `^(a+)+$` with a crafted argument stalls the whole backend; (b) descriptions, schemas and results could carry characters a person does not see but a model reads (Unicode tag characters, zero-width and bidi controls): instructions hidden from the owner, who approves the call; (c) the risk floor of ADR-091 split the raw name, so full-width letters (`list_ｄｅｌｅｔｅ`) hid `delete` from it |
| In the desktop app the sandbox needs Docker, which most users lack | **True.** Without Docker the two sandbox tools were still offered: the model chose them, the call failed with a raw `[Errno 2]` or Docker's own "cannot connect", and the Tools page said only "not found". Code never ran on the host instead: that stays a rule |
| The audit writes to the database synchronously inside async code | **True.** The Tool Gateway wrote up to three records per call on the event loop (under the chain's thread lock), and nine async routes did the same. On the desktop app the API, the runs and the voice share that loop |
| Prompt-injection defences are heuristic | **True of the input filter**, by design (ADR-056, ADR-065): it is one layer. The structural ones are not heuristic: provenance taint (a HIGH action after untrusted content always asks), the MCP risk floor, approvals, the exposed-tools list. This ADR removes the hidden-text channel and does not add another heuristic |

## Decision

### 1. MCP (`skills/mcp_schema.py`, `skills/mcp_bridge.py`)
1. **Regexes of a schema.** Every `pattern` and every key of `patternProperties` is parsed (Python's own parser) before the tool is listed. The tool is refused, and logged, when a regex:
   - repeats a repetition whose count varies (`(a+)+`, `(\w+\s?)*`, `(.*a){20}`); a fixed count inside (`(?:\d{2}){3}`) is fine;
   - refers back to a group (`\1`, `(?(1)…)`);
   - is longer than `MAX_PATTERN_CHARS` (256) or is not valid.

   Keys of `properties`, `$defs`, `definitions`, `dependentSchemas` are names, not keywords: a property called `pattern` is not read as a regex. The walk is iterative and runs before the validator, like the depth check of ADR-088.
2. **Hidden text.** Format (Cf) and control (Cc) characters, except line breaks, tabs and ZWJ (emoji), are removed from: the tool's description, every string of its schema, the text of a result, and the error the Tools page shows. A property **name** holding one refuses the tool: it cannot be changed without breaking the call.
3. **Risk floor names.** The name is folded with NFKC and its hidden characters removed before the words are split (ADR-091 unchanged otherwise).
4. **Split.** The checks of what a server says (`schema_problem`, `regex_problem`, `visible_text`, the size and depth limits) move to `mcp_schema.py`; `mcp_bridge.py` re-exports them and goes from 914 to under 900 lines.

### 2. The desktop sandbox without Docker (`workers/sandbox.py`, `skills/sandbox_skill.py`, `api/tools.py`)
1. **States.** `sandbox_state()` is `service` (the Compose sandbox service), `ready`, `not_running` (the program is there, its engine does not answer `docker version`) or `not_installed`. The engine's answer is kept 30 s; the probe has a 5 s timeout and runs in a thread.
2. **No Docker program:** `execute_python_code` and `execute_shell_script` are not offered to the model at all.
3. **Docker installed, engine stopped:** the tools stay (Docker Desktop often starts after the session), and a call answers at once, exit 127, "Docker is installed but not running. Start Docker Desktop and try again", without starting any process.
4. **Never on the host.** In every state, code runs in a container or not at all; each answer says so.
5. **The Tools page** asks Docker on every visit (in a thread) and shows the state: *available*, *installed but not running*, *not installed*, with what to do. If Docker was installed or removed since the last visit, the sandbox skill is refreshed: no restart.

### 3. The audit off the event loop
1. The Tool Gateway writes its records through `_log_audit_async` (`asyncio.to_thread`). The coroutine still waits for each record, so the order (intent, then outcome) and fail-closed audit (no record, no side effect) are unchanged. A cancellation while a record is written does not stop the write: the thread finishes it.
2. The async routes that wrote audit records on the loop now do it in a thread: backup and restore, access-key rotation, memory trust, document upload, MCP, Google and ChatGPT sign-in and sign-out, settings and home devices.
3. A test reads the backend's source: no `async def` may call a synchronous audit writer directly.
4. **Left as it is:** importing, enabling and deleting a skill also swap the skill registry, which stays on the loop; these are rare owner actions.

## Consequences
- An MCP server can no longer stall the backend through a regex, nor show the owner a description or result different from what the model reads.
- A legitimate tool with a backtracking-prone pattern is not listed; the server's log line says which pattern. No pattern is rewritten.
- On a PC without Docker the assistant is not offered tools it cannot use, and the owner sees why and what to do.
- One more `docker version` per Tools page visit (at most 5 s, in a thread).
- **Tests:**
  - `tests/desktop/test_desktop_without_docker.py`: no Docker (no tools, a call starts no process), Docker stopped (tools kept, one probe for two calls, probe again after 30 s), the real probe against a fake `docker` on this system's PATH (`docker.cmd` on Windows; an engine that answers, fails, names no server, never answers), the Tools page and the tools following Docker being installed and removed, the sandbox service;
  - `tests/desktop/test_desktop_audit_off_loop.py`: the loop turns during a slow audit write, fail-closed kept, eight concurrent calls write one valid chain, a cancellation keeps the record, the source guard;
  - `tests/security/test_mcp_hidden_text_and_regex.py`: hidden text, catastrophic and ordinary patterns, names that look like keywords, look-alike letters in the risk floor, and a real MCP server over Streamable HTTP;
  - `frontend/tests/tools.test.tsx`: the three Docker states on the Tools page.
- **Residual:** an alternation of overlapping branches under a repetition (`(a|aa)+`) is not detected; it backtracks polynomially, not exponentially. A server can still change a tool between two listings after the owner lowered its risk; the floor still applies, and pinning a tool's definition to its lowered risk is a separate decision.
- Threat model: T20, T26, T29, T30.
