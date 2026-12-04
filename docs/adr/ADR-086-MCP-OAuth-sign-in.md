# ADR-086: OAuth sign-in to MCP servers

## Status
**Accepted** (2026-12-04). Requested by the owner, after the fact-check of the CI/MCP technical log, where it was item MCP-005.

## Context
- **Fixed tokens only.** Until now an MCP server that wanted a login needed a fixed bearer token, kept in the keyring as `AEHUB_MCP_TOKENS` (ADR-033). Many hosted MCP servers offer only OAuth: the MCP specification has the client discover the server's authorization server, register itself, and sign in with PKCE.
- **The SDK already does the protocol.** The MCP SDK ships `OAuthClientProvider`. It covers:
  - discovery of the authorization server;
  - dynamic client registration;
  - PKCE and the `state` check;
  - the code exchange and the token refresh.

  What it leaves to the application:
  - where the tokens are kept;
  - how the browser reaches the sign-in page;
  - how the code comes back.
- **Size of a stored value.** Windows Credential Manager holds at most 2560 bytes per value, in UTF-16: 1280 characters. A JSON document with an access token, a refresh token and a client registration is often longer.

## Decision

### The flow

```mermaid
sequenceDiagram
    actor Owner
    participant Page as Tools page
    participant API as ÆHub API
    participant SDK as MCP SDK (OAuthClientProvider)
    participant Server as MCP server
    participant Auth as Authorization server

    Owner->>Page: Sign in
    Page->>API: POST /api/tools/mcp/oauth/connect {url}
    API->>SDK: list the tools, with an interactive provider
    SDK->>Server: request without a token
    Server-->>SDK: 401
    SDK->>Auth: discovery, client registration
    SDK-->>API: the sign-in address (redirect handler)
    API-->>Page: {url}
    Page->>Auth: the browser opens the sign-in page
    Owner->>Auth: approves
    Auth-->>API: GET /api/tools/mcp/oauth/callback?code&state
    API->>SDK: the code (callback handler, matched by state)
    SDK->>Auth: code + PKCE verifier → tokens
    SDK->>Server: the tool list, with the token
    API-->>Page: 303 → /control-plane/tools?mcp=signed_in
```

1. **Who and which server.**
   - Only the owner can sign in or out.
   - Only a server in `AEHUB_MCP_ALLOWED_SERVERS` can be signed in to.
   - A fixed token for the host wins: the sign-in is refused with 409, and the provider is not used.
2. **The sign-in** (`app/skills/mcp_oauth.py`, `app/api/mcp_oauth.py`).
   - `POST /api/tools/mcp/oauth/connect` starts the SDK with two handlers:
     - the redirect handler hands the sign-in address to the page, and registers the waiting flow under the `state` the SDK generated;
     - the callback handler waits, at most 10 minutes, for the code.
   - `GET /api/tools/mcp/oauth/callback` matches the `state`, passes the code (and `iss`, RFC 9207) to the SDK, and waits for the exchange. Then it sends the browser back to the Tools page with `?mcp=signed_in`, or `?mcp=refused`.
   - A `state` is used once. An unknown or expired one gets an error page.
   - ÆHub registers as a public client (`token_endpoint_auth_method: none`). PKCE protects the code; there is no client secret to keep.
   - The return address is this API's own, like Google's (ADR-046, ADR-064), or `AEHUB_MCP_REDIRECT_URI` behind a proxy. A client registered for another return address is registered again.
3. **Every other connection is silent.**
   - With tokens kept, each connection gets a provider that adds them and renews them, and never opens a page.
   - Without tokens, or when the renewal fails, a call fails with `LoginNeeded`. A run never waits on a browser.
   - The server's state on the Tools page becomes **login**, not error. The SDK reports a 401 only as "an error response", so the client's transport notes a 401 itself.
4. **Where the tokens live.**
   - **Desktop app:** the OS keyring.
   - **Docker:** the encrypted vault (ADR-059).
   - **Elsewhere:** this process only, so after a restart the owner signs in again.

   There is one secret per server, `AEHUB_MCP_OAUTH_<12 hex>`, holding the tokens, the client registration and the return address. A value longer than 1000 characters is written in parts (`…_1`, `…_2`, with `parts:N` under the name), so it fits Windows Credential Manager. Tokens are never written to a file or to the database in clear. An unreadable value counts as signed out, and is logged without its content.
5. **Where a connection may go.** Every request of the MCP client, the OAuth ones included, is checked before it is sent:
   - https, or http only on this computer;
   - a host other than the server's own (the authorization server it names) only when it resolves to public addresses (`SSRFProtector`), unless both are on this computer.
6. **Sign out.** `DELETE /api/tools/mcp/oauth?url=…` forgets the tokens and the registration, then lists the servers again.
7. **Audit.** Signing in and out are written to the audit chain (`mcp.oauth.sign_in`, `mcp.oauth.sign_out`), with the server's address; the tokens never are.

### The interface
STRUMENTI → MCP servers shows, for each server:
- its state, which can now be **wants a sign-in**;
- **Sign in** when it wants one and has no fixed token;
- **signed in** and **Sign out** once signed in.

Back from the server's page, the Tools page says whether the sign-in was done or refused.

## Consequences
- An MCP server that offers OAuth works without a token pasted by hand, and stays signed in across restarts wherever a keyring or the vault exists.
- **Tests** (`tests/agent_engine/test_mcp_oauth.py`) run against a real MCP server over Streamable HTTP, with the SDK's own authorization server in memory:
  - the full sign-in: registration, PKCE, callback, tools listed, a call with the token, one sign-in page ever;
  - a run that never opens a page;
  - sign-out;
  - a refused sign-in;
  - storage in parts under the Windows limit;
  - unreadable tokens;
  - where a connection may go;
  - the routes: owner only, allowlisted servers only, a fixed token wins, foreign origins refused, audit.

  The frontend test (`tests/tools.test.tsx`) covers Sign in, the return and Sign out.
- **Still to verify by hand.** Real hosted servers may ask for scopes or behave differently from the SDK's reference server; that needs a sign-in to a real server.
