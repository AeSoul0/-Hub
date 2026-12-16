# ADR-026: Tools, SKILL.md skills, policy and security from the Control Plane (F5)

## Status
**Accepted** (2026-10-26, the fifth milestone of the frontend roadmap, F5)

## Context
Every tool goes through the Tool Gateway: policy, guardrails, approvals, provenance, audit and budget. Until F5, though, the interface showed almost none of it:

| Gap | Detail |
|---|---|
| Tool catalogue | Which tools the agent had, and the risk of each, was not visible |
| Workspace policy | It existed in code (`WorkspacePolicy`), but always meant "every tool": there was no way to turn one off |
| Settings from the environment only, with a restart | The skill index (`AEHUB_TOOL_SELECTION`, `AEHUB_TOOL_TOP_K`) and the allowed MCP servers (`AEHUB_MCP_ALLOWED_SERVERS`) |
| Security page | Still in the old style, in English only, and it did not say where the content read by the tools came from |

The user also asked to use skills downloaded from the internet in the `SKILL.md` format, the open standard of Claude Code, Codex and OpenClaw: "just download them and plug them in, nothing complicated". In 2026, however, skill registries saw campaigns of malicious skills (ClawHavoc on ClawHub) that hid downloaders and encoded payloads in their instructions.

## Decision

### 1. Turning a tool off is a setting: `AEHUB_DISABLED_TOOLS`
- It changes with no restart, with the same mechanism as M12: it is validated and written to the audit as `settings.update`.
- The `PolicyEngine` applies it through `WorkspacePolicy.denied_tools`.
- A tool that is off is not shown to the model. If the model asks for it anyway, the call is refused ("disabled in the Control Plane") and does not start.
- The skill index does not index it.
- It applies to new runs and to every later call, subagents included.

### 2. The skill index and the MCP servers become settings
`AEHUB_TOOL_SELECTION`, `AEHUB_TOOL_TOP_K` (1 to 50) and `AEHUB_MCP_ALLOWED_SERVERS` are read with `config_value`: the database first, then the environment. MCP addresses accept only `http(s)`, with no credentials.

### 3. Importing `SKILL.md` skills

```mermaid
flowchart TD
    S[Link or file text] --> G{GitHub page?}
    G -- yes --> R[raw.githubusercontent.com address]
    G -- no --> D
    R --> D[Download: https only at every redirect,<br/>SSRF check at every hop, ≤ 100,000 characters]
    D --> F[Front matter: name, description]
    F --> W[Warnings shown, never blocking]
    W --> O[Saved OFF, with its SHA-256]
    O --> V[Owner reads the whole text and the warnings]
    V --> ON[Turned on]
    ON -- "text changed on re-import" --> O
```

- **Only the text is imported.** The files attached to the skill (`scripts/`, `references/`, `assets/`) stay out, and nothing is run.
- **Front matter.** A small parser reads `name` and `description`, with quoted values and `>`/`|` blocks, with no YAML library. The name becomes a slug of at most 64 characters.
- **Warnings**, shown without blocking, for:
  - commands that download and run something;
  - long encoded blocks;
  - sentences that ask to ignore the instructions;
  - secrets;
  - attached files;
  - external links.
- **A new skill starts off.** Before it is turned on, the SKILLS page shows its whole text and its warnings.
  - Importing the same text again leaves the skill as it was.
  - A changed text turns the skill off again until it is read again.
- **Storage.** Each skill is a row of `imported_skills` with its SHA-256. Import, turning on, turning off and deleting are written to the audit (`skill.*`) before they happen.

### 4. The agent uses the skills that are on with one tool: `use_skill(name)`

| Question | Answer |
|---|---|
| What it returns | The skill's `SKILL.md` text |
| Trust | The output is marked *untrusted*. After reading it the run is marked, and every high-risk action asks for approval even if the tool does not ask on its own. Every action still goes through the Tool Gateway. A skill adds no tool, runs no file and grants no permission |
| What the model sees | Only the names of the skills that are on, in the tool's schema. The descriptions feed only the skill index, so a task that resembles a skill gets the tool picked. Since ADR-109: one index entry per skill, and `find_skill` searches the skills by what they do, as untrusted output |
| When it exists | Only while at least one skill is on. The skill registry now knows which skill declares each tool and reloads a skill's tools when they change (`refresh_skill`). A tool runs only from the implementation of the skill that declared it |

### 5. New APIs

| Route | What it gives |
|---|---|
| `GET /api/tools` (read-only) | Every skill with its tools (risk, approval, network, files, file changes, untrusted output, on or off); the index's state; the folders allowed to the tools and the API host, read-only because they are start-up parameters; the MCP servers; the sandbox (Docker present, image, memory, network) |
| `/api/skills` | List, a skill's text, import, turning on, deleting. Writes are for the admin only |
| `GET /api/audit` | Says for each entry whether the tool returns untrusted content, and filters by tool |
| Run view | Lists the tools the index picked |

### 6. Interface, in Italian and in the Nucleo's style

| Page | Contents |
|---|---|
| TOOLS | The catalogue with a switch for each tool; the skill index; boundaries (folders and host read-only, MCP servers editable); the sandbox |
| SKILLS | Import from a link or a file; for each skill its text and warnings, turning on, deleting with confirmation |
| SECURITY | The audit chain; what provenance means; the log with filters by decision, by tool and "external content only", including the changes made from the Control Plane |

## Consequences
- `tests/security/test_api_surface.py` lists the new routes. None of them starts work: a skill is used only through the engine and the Gateway.
- The first download of a skill from GitHub makes one request to `raw.githubusercontent.com`, only when the user presses Import.
- The MCP bridge stays as it was: the list of allowed servers now changes from the interface, but a real MCP client is out of F5 (it came with ADR-033).
- The interface coverage (`docs/coverage/frontend-coverage.md`) goes from 62.5% to 74%.
