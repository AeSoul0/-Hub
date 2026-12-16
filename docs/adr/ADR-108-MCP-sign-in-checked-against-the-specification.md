# ADR-108: MCP sign-in checked against the specification

## Status
**Accepted** (2026-12-16). Roadmap point 9 (the owner's "migliorare l'app Aurora" brief): MCP OAuth with PKCE, discovery, registration and refresh, tokens kept safe, a Disconnect button, and no yellow Connect button. Builds on ADR-086 (OAuth sign-in) and ADR-097 (Connections in one click) and keeps them as they are.

## Context
- **What was already there.** ADR-086 and ADR-097 sign in through the MCP Python SDK (`mcp.client.auth.OAuthClientProvider`, 2.3.0): protected-resource and authorization-server discovery, Client ID Metadata Documents or dynamic registration, PKCE, the `resource` parameter, refresh, tokens in the system key store (`SecretTokenStorage`), Reconnect and Disconnect on TOOLS → Connections. The SDK also checks that the authorization server's metadata names the issuer it was fetched from (RFC 8414 section 3.3) and the `iss` of the answer (RFC 9207).
- **What was not proved.** No test showed, against a real server, that the sign-in asks the right addresses in the right order, sends an S256 challenge and the resource, or that the tokens stay in the key store. No test covered an authorization server that names another issuer.
- **Two defects** the new tests found:
  - a sign-in refused **before** the service's page (another issuer, a refused registration, an unreachable server, no page in time) left the new return address in the key store, and on a reconnect dropped the client registered before;
  - the refusal read "LoginNeeded: … wants a sign-in", because the SDK's error is wrapped in the 401 that started the sign-in: the owner did not learn why.
- **The yellow buttons.** Connect and Reconnect on Connections, the custom address's Connect, and Sign in on the MCP servers list used the `go` variant, which the design system keeps for saving or confirming (Z2, `Button.tsx`). Every service row was amber.
- **T3 Code** (MIT), `apps/server/src/mcp/McpClientOAuth.ts`, requires that the metadata names the issuer it was fetched for and binds a grant to its issuer and token endpoint. The idea of testing this came from there; no code was copied, since the SDK already does the checks.

## Decision
1. **Proved against a real server** (`tests/desktop/mcp_auth_server.py`, the SDK's own authorization server over Streamable HTTP on this computer, now recording the paths asked):
   - the discovery asks the protected-resource metadata, then the authorization server's, then registers (`/register` with the desktop return address);
   - the sign-in page carries an S256 challenge of 43 characters, the resource (the server's address), and a state; the code is exchanged at `/token`.
2. **A start that fails keeps what was there.** `mcp_oauth.start` copies the server's key-store document before it changes it and writes the copy back on every failure before the page (task error, timeout). A refused reconnect leaves the sign-in, the client and the tokens there were.
3. **The reason in plain words.** `_describe` looks under `LoginNeeded` for the error that caused it; an issuer mismatch reads "its sign-in server presented itself as another server (issuer mismatch), so ÆHub stopped". The page shows it after "Not connected:".
4. **Tokens only in the key store**, now tested: after a sign-in, neither the access nor the refresh token appears in the log, the Tools page's routes (MCP status, services), the settings, the audit, the model's tool list, or a tool's result.
5. **Plain buttons.** Connect, Reconnect, the custom Connect and Sign in use the plain button; amber stays on the buttons that save (Google's "Save and continue", the allowlist's Save, the index's Apply). Disconnect keeps its quiet link style. No new colour or component.

## Consequences
- An authorization server that lies about its issuer cannot take a sign-in, and the owner reads why; a refused reconnect costs nothing.
- The Connections card reads as a list again: one amber button on the page means "save".
- **Tests**:
  - `tests/desktop/test_desktop_mcp_connect.py`: the specification's steps, the other issuer refused with nothing kept, a refused reconnect keeping the sign-in, the tokens never leaving the key store;
  - `tests/desktop/test_desktop_mcp_page.py`: in a real Chromium over the static export, Italian on 360 px and English on 1280 px, the Connect buttons are not amber, the custom address takes https only, the page names no token;
  - `frontend/tests/mcpServices.test.tsx`, `frontend/tests/tools.test.tsx`: Connect, Reconnect, Disconnect and Sign in do not carry the `go` style.
- **Limits.** Google's services still need the owner's client (ADR-097). The issuer check is the SDK's: if a later SDK dropped it, the desktop test would fail.
