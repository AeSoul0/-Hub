# ADR-098: Aurora in editors, through the Agent Client Protocol

## Status

Proposed (2026-12-13).

## Context

The Agent Client Protocol (ACP, [agentclientprotocol.com](https://agentclientprotocol.com)) is the open standard
that connects coding agents and editors. The editor starts the agent as a child process and the two speak JSON-RPC 2.0
over stdin and stdout. Version 1 is the stable protocol. Version 2 has been in preview since 2026-11-20. Zed,
JetBrains IDEs, Neovim plugins and other clients implement it.

Before this decision, Aurora could only be used from ÆHub's own pages, by voice or text. An editor could not ask it
anything, and so it could not show Aurora's tool calls or its requests for approval.

ACP fits ÆHub in two ways:

- **Agent side:** ÆHub answers editors. This is what this ADR does.
- **Client side:** ÆHub drives other ACP agents. It is left out for now: Aurora already has its own subagents
  (ADR-029), and an external agent would need its own sandbox and policy story.

## Decision

### A bridge, not a second engine

`backend/acp.py` is the ACP agent. It is a thin bridge to the ÆHub that is already running, either the desktop app
or Docker. It does not import or start the engine, and it holds no policy of its own:

```mermaid
flowchart LR
    E[Editor] -- "JSON-RPC, stdio" --> B[acp.py]
    B -- "POST /api/orchestrator/ask (live, text)" --> H[ÆHub]
    H -- "SSE /api/events?scope=workspace" --> B
    B -- "session/update, session/request_permission" --> E
    B -- "POST /api/approvals/{id}, /api/runs/{id}/cancel" --> H
```

- A prompt runs as a command of an ÆHub conversation called `acp-<id>`. It goes through the same endpoint as the
  Nucleo, so triage, tool policy, approvals, budgets, the Critic, the output guardrail and the audit all apply
  unchanged. The conversation also appears in the Nucleo's history.
- Live events become ACP updates. A tool call is reported when it is proposed, set to `pending` while it waits for
  approval, and closed when it completes. Plans become `plan` updates. Only drafts in the `final` state are streamed,
  because `processing` and `refining` text can still change (ADR-079), and an editor cannot take back text it was
  sent.
- The turn ends with the reply, with `answer.final` or `answer.failed` (ADR-050), or with `run.resumed` after an
  approval. If ÆHub restarts during a turn, the turn ends and the bridge says so (ADR-053).

### Approvals become permission requests

The approval rules stay as they are (ADR-023, ADR-037, ADR-044, ADR-091):

| ACP | ÆHub |
|---|---|
| `session/request_permission` | sent for each pending approval of the conversation, with the tool, its risk and all of its arguments read from the parked run (`GET /api/approvals`), plus the file paths as `locations` |
| Options | only `allow_once` and `reject_once`. ÆHub never remembers a yes, so there is no `allow_always`. There is no `reject_always` either |
| `selected` + allow option | `allow`, the same request as the approval button |
| anything else: `cancelled`, an unknown option, a malformed answer, an error | `deny` |
| arguments that cannot be read | nothing is asked in the editor. The editor shows a message, and the owner decides in ÆHub, where the exact call is shown |
| `session/cancel` | `POST /api/runs/{id}/cancel`. A run parked on an approval has that approval denied |

An approval of another conversation is never asked in the editor.

### Identity: a device key

The bridge signs in with a device key (ADR-089), never with the owner's login key. The editor then appears under
SYSTEM as **Editor (ACP)**. Its sign-ins are audited, and it can be revoked on its own.

- `acp.py --login` is ACP terminal authentication. For an editor that advertises `auth.terminal`, the agent offers
  it in `authMethods`, and the editor runs it in a terminal. On the computer where ÆHub runs, it asks the owner to
  confirm, enrolls the device with the owner's key from the system keyring, and saves the device key in the
  keyring. On another computer, it asks for a device key created in SYSTEM.
- `AEHUB_ACP_KEY` passes the key from the editor's settings when there is no keyring.
- Until a key exists, `session/new` answers `auth_required` (-32000).

The desktop engine writes its address to `desktop-api.json` in its data folder once it answers, and removes the
file when it stops, because its port changes at every start. Only a loopback `http://127.0.0.1:<port>` is read from
the file. `AEHUB_URL` takes precedence. Without either, the Docker address `http://127.0.0.1:3002` is used.

### What the agent offers

| | |
|---|---|
| Protocol | version 1. An editor that asks for another version gets 1 back |
| Prompts | `text`, `resource_link` (named in the text), `image` (PNG, JPEG, WebP), `resource` with text. Embedded files become attachments, which the engine reads as untrusted reference data (ADR-096) |
| Sessions | `session/new`, `session/prompt`, `session/cancel`, `session/close`. `cwd` must be absolute, as a POSIX, Windows drive or UNC path |
| Not offered | `session/load`, `session/resume`, `session/list`, modes, config options, the editor's `fs/*` and `terminal/*` |

### The editor's MCP servers

ACP lets the editor pass MCP servers in `session/new`, and v1 asks every agent to support stdio servers. ÆHub does
not start them. In ÆHub, an MCP server is connected from TOOLS → Connections (ADR-097), with its allowlist, its
sandbox and its risk floor (ADR-085, ADR-088, ADR-091, ADR-094). A command that an editor names in a request would
bypass all of those checks. The agent advertises `mcpCapabilities` as `false` for http and sse. When the editor names
servers anyway, the first prompt says where to connect them instead. Keeping ÆHub's MCP client on the current MCP specification is
the work of the Connections change (ADR-097), not of this one.

### Transport details

- One JSON message per line, UTF-8. The pipes are read and written as bytes, so a cp1252 or ASCII console encoding
  cannot change what goes over the wire. stdout carries only protocol messages, and everything else goes to stderr.
- `\r\n` line ends are accepted. Broken JSON and batches get a JSON-RPC error. A message over 16 MiB is dropped
  without being held in memory.
- Each request runs in its own task, so `session/cancel` and permission answers arrive while a prompt runs.
- When the editor closes stdin, the bridge stops its turns and exits.

## Consequences

- Editors get Aurora with the same protections as the Nucleo. Nothing an editor sends can approve an action without
  a selected "allow once" for that exact call.
- ÆHub must be running. The bridge does not start it, and it says where it looked when it gets no answer.
- The conversation lives in ÆHub. An editor restart starts a new session, and the old one can still be read in the
  Nucleo. Supporting `session/load` and `session/list` would map them to ÆHub's conversations, and is left for later.
- `tests/desktop/test_desktop_acp.py` runs the real `acp.py` against a fake ÆHub on Windows and Linux: the protocol
  edge cases, sign-in, streaming, approvals, cancellation, restarts, MCP servers and `--login`.
- The bundle ships `acp.py` and a `version.json` with the app's version (`agentInfo.version`).
