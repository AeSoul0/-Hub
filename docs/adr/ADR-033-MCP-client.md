# ADR-033: MCP client

## Status
**Accepted** (2026-11-25, after Q1; the user's decision of the same day: high risk with an approval for every MCP tool, token in the keyring)

## Context
- **The MCP bridge was a stub.** `mcp_bridge.py` checked the address against `AEHUB_MCP_ALLOWED_SERVERS` (ADR-026), but connected to no server and exposed no tool.
- **The `mcp` 2.3 package was already among the dependencies.** It has a Streamable HTTP client (`mcp.Client`, `streamable_http_client`) and the `MCPServer` server, which also serves in tests.
- **What a server's tool does cannot be known.** The server declares a description and some `annotations` (for example `readOnlyHint` or `destructiveHint`), but they are third-party text: a server can declare "read-only" for a tool that deletes.
- **Some servers need a sign-in** (for example Notion or a calendar). Keys in ÆHub never sit in a file or in the database: the launcher keeps them in the system keyring and passes them to the backend in the environment.

## Decision
1. **A real client, Streamable HTTP only.**
   - The client connects only to the addresses in `AEHUB_MCP_ALLOWED_SERVERS`.
   - Addresses must use https, or http only towards this computer (`localhost`, `127.0.0.1`, `::1`). A token never crosses the network in clear.
   - **No stdio servers:** that would mean launching a local command, which is another boundary.
   - Redirects count only within the same origin, as the SDK already does.
2. **Each server: `list_tools()`.** The client asks for the tools:
   - on start, in the background, so a slow server does not block the API;
   - when the list of servers changes;
   - from the **Reconnect** button on TOOLS (`POST /api/tools/mcp/refresh`, owner only).

   A server that does not answer shows its error and has no tools; the others do not change.
3. **A single skill, `mcp`.** Each tool becomes `mcp_<server>_<tool>`, at most 64 characters, safe for every provider. The server's name comes from the host: `https://mcp.notion.com/mcp` → `notion`, `http://127.0.0.1:9000/mcp` → `local9000`. A name already taken skips the tool, with a warning in the log.
4. **The owner decides the risk, not the server.** **Refined by ADR-091:** the owner lowers a tool only above its floor, which is high unless the server declares it read-only and its name is a plain read.
   - Every MCP tool starts at **high** risk and asks for approval **on every call** (`requires_approval`).
   - The owner lowers it tool by tool from TOOLS: `AEHUB_MCP_TOOL_RISK`, `tool=low|medium`. Setting it back to high removes the entry.
   - The server's `annotations` do not count.
   - Lowered or not, an MCP tool's output stays **untrusted**. It reaches the model inside the `<untrusted_tool_output>` fence, and after it every high-risk action waits for a human (PolicyEngine).
   - A risk change applies from the next run, without reconnecting.
5. **Sign-in: one token per host, in the keyring.**
   - The `AEHUB_MCP_TOKENS` secret is `host=token,host=token`, with the host and its port, if any.
   - The launcher (`scripts/aehub.py setup`) stores it in the keyring and passes it to the backend.
   - The client sends it as `Authorization: Bearer` **only** to its host.
   - **No OAuth:** servers that only accept OAuth stay out until it is really needed. **Superseded by ADR-086**, which adds OAuth sign-in.
6. **Each call opens its own connection and closes it.**
   - No session stays open between runs.
   - Limits: 15 seconds to connect and read the list, 60 seconds for a call, 8000 characters of result.
   - Results become text:
     - images and binary resources are named, not passed;
     - `isError` becomes a failed call, recorded as such by the Tool Gateway.
7. **Everything goes through the Tool Gateway,** like any other tool: policy, disabled tools, the input schema the server declares, approval, audit, budget.

## Consequences
- MCP tools appear in the TOOLS catalogue, in the **MCP servers** tab, each with a risk menu. The Boundaries section shows each server's state: connected and with how many tools, or the error. It also says whether there is a token in the keyring.
- A new server can do nothing without a click from the owner: either approving the single call, or lowering that tool's risk.
- The skill index sees the MCP tools' description and name: a task that names them picks them, the others do not.
- The tests (`tests/agent_engine/test_mcp_client.py`) start a real `MCPServer` on `127.0.0.1` and check:
  - the tool list, a call and an error;
  - a lowered risk;
  - the token sent only to its host;
  - a silent server;
  - outbound http refused;
  - with the real engine, the run stopping on the approval without calling the server.

## Alternatives considered
- **Trusting the server's `annotations`** for the risk: third-party text, so no.
- **One skill per server:** the registry does not remove skills at runtime. A single skill is updated with `refresh_skill`, like the imported skills.
- **OAuth straight away:** more code and a browser flow. The token covers the servers that accept it; OAuth is added when a server needs it.
- **stdio servers:** convenient, but they open the execution of local commands, and would need a boundary of their own.
