# ADR-085: Limits of the MCP client

## Status
**Accepted** (2026-12-04). From the external CI/MCP technical log, after a fact-check of each item against `backend/app/skills/mcp_bridge.py` and the MCP SDK.

## Context
ADR-033 made every MCP tool HIGH risk with untrusted output, behind an allowlist of servers. The log raised eight items. The fact-check found:
- **MCP-001, true.** The output limit (8000 characters) applied only after the whole result was in memory. Nothing bounded the size of a server's HTTP answer, and the client's read timeout is 300 s.
- **MCP-002, already covered.**
  - The MCP SDK does not let httpx follow redirects; its own transports follow a redirect only within the endpoint's origin, or to its https upgrade.
  - The servers are the owner's allowlist. Over https, the certificate is checked against the host name, so DNS rebinding cannot turn an allowlisted name into a host inside the network.
  - Plain http goes only to loopback.
- **MCP-003, partly true.** The Tool Gateway already validates the arguments of each call against the remote schema, and a malformed schema denies the call. But the schema itself, the server's text, went into every request to the model: an invalid or huge schema could break every run.
- **MCP-004, minor.** `host=token,...` split the first `=`, so a token with `=` worked, but a token with a comma could not be written.
- **MCP-005 (OAuth), a feature.** Out of scope here.
- **MCP-006, by design.** One connection per call (ADR-033): no long-lived session between runs.
- **MCP-007, true.** The servers were listed one after the other, each up to 15 s.
- **MCP-008.** The checks above needed tests.

## Decision
1. **Answer size** (`MAX_RESPONSE_BYTES`, 4 MB).
   - The MCP client's transport counts the bytes of every answer while it reads them, whether it is a page of tools or a call's result.
   - Past the limit the read stops with `ResponseTooLarge` and the call fails. A truncated answer is never passed on as if it were whole.
   - The client keeps the SDK's timeouts, and httpx still follows no redirect.
2. **Result text.** `_result_text` stops at `MAX_OUTPUT_CHARS` while it builds the text, and marks what it left out.
3. **Schemas.** A tool is not listed when its input schema:
   - is not an object;
   - is larger than `MAX_SCHEMA_BYTES` (32 KB);
   - describes an input that is not an object;
   - is not a valid JSON Schema (`check_schema` of its draft).

   It is logged, and it is missing from the server's tools on the Tools page. A schema without `type` gets `"type": "object"`.
4. **Discovery.** All allowlisted servers are listed at the same time, each with its own 15 s timeout. Their tools are then bound in the allowlist's order, so a name clash is renamed the same way whoever answers first.
5. **Tokens.** `AEHUB_MCP_TOKENS` also takes a JSON object `{"host": "token"}`. A JSON value that cannot be read gives no token, and is logged without its content.

## Consequences
- A server can no longer fill the backend's memory with one answer, nor break every run with one tool's schema.
- One slow or silent server delays the Tools page by its own timeout only, not by the sum of all timeouts.
- **Tests** (`tests/agent_engine/test_mcp_client.py`, against a real MCP server over Streamable HTTP):
  - an answer past the limit fails while it is read;
  - a long text stops at the output limit;
  - bad schemas are left out;
  - two silent servers take one timeout, not two;
  - JSON tokens are read.
- OAuth for MCP servers (MCP-005) stays open, as a feature to decide on its own.
