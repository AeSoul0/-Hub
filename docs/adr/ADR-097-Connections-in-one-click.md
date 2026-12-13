# ADR-097: Connections in one click (MCP, Google included)

## Status
**Accepted** (2026-12-13), for 1.0.3. Requested by the owner while testing MCP servers with real accounts: connect a service as Claude's connectors do, by signing in on the service's own site, Google included, then the model can use it. Builds on ADR-086 (OAuth sign-in) and keeps ADR-033, ADR-091 and ADR-094 as they are.

## Context
- **Two steps, two places.** Connecting an OAuth MCP server took: typing its address into the allowlist (TOOLS → Boundaries), saving, waiting for the reconnection, then **Sign in** in the server list. Nothing said which addresses exist.
- **Hosted services.** Checked on 2026-12-13 (an `initialize` without a token, then the protected-resource and authorization-server metadata): Notion, Linear, Atlassian, Sentry, Canva, Miro, Vercel, Supabase and Stripe answer 401 over Streamable HTTP, name their authorization server, and register clients (`registration_endpoint`); most also accept Client ID Metadata Documents. Hugging Face answers without a sign-in.
- **Google** publishes official MCP servers (Gmail, Drive, Calendar, Docs, Sheets, Tasks…) at `https://<service>mcp.googleapis.com/mcp/v1`, but accounts.google.com registers no client: the specification's *pre-registration*. Each user creates an OAuth client once ("Personal mode" in Google Cloud needs no app verification). `/mcp/v1self` is Google's endpoint for clients without form elicitation, which ÆHub's is.
- **The specification** (2025-11-25, 2026-07-28): a client uses a pre-registered client when it has one, then a Client ID Metadata Document, then dynamic registration (deprecated, still in force for at least twelve months); a client that registers dynamically must state `application_type` (`native` for a desktop app with a loopback return address).
- **A restart forgot when tokens expire.** The SDK learns an access token's expiry only from a token it receives. After a restart it sent the stored, expired access token, took the 401 for a refused sign-in and asked for a new one, although the refresh token still worked: an hour after any sign-in, every restart meant signing in again.

## Decision

### 1. One button: Connect
TOOLS → **Connections** lists the known services (`skills/mcp_catalog.py`), the servers already connected, and a field for any other address.

```mermaid
sequenceDiagram
    actor Owner
    participant Page as Connections
    participant API as /api/tools/mcp/services
    participant Settings as Allowlist (setting, audited)
    participant SDK as MCP SDK
    participant Site as Service's site

    Owner->>Page: Connect
    Page->>API: POST /connect {id | url}
    API->>Settings: add the server (if absent)
    API->>SDK: start the sign-in (ADR-086)
    API-->>Page: the sign-in link
    Page->>Site: opens it (system browser in the desktop app)
    Owner->>Site: signs in, approves
    Site-->>API: callback with the code (ADR-086)
    Note over API: tokens in the keyring / vault, tools listed
    Page->>API: GET (on focus): connected, N tools
```

1. **Connect** (`POST /api/tools/mcp/services/connect`, owner only, from an ÆHub page only):
   - adds the server to `AEHUB_MCP_ALLOWED_SERVERS` through the settings' own `save_settings` (validated, audited as `settings.update`), when it is not there;
   - starts the ADR-086 sign-in and returns its link; a server that needs none (a fixed token, or open to all) is connected at once.
2. **A sign-in that ends without tokens leaves nothing.** Refused on the site, cancelled from the page (`POST …/cancel`), not started (the server does not answer), or not finished in 10 minutes: no token is kept, and a server that Connect added leaves the allowlist again. A server that was already allowed stays. Pressing Connect again replaces the waiting sign-in: the old link stops working, the clean-up passes to the new one.
3. **Disconnect** (`DELETE /api/tools/mcp/services?url=`) forgets the tokens (audited `mcp.oauth.sign_out`) and takes the server out of the allowlist.
4. **States** (`GET /api/tools/mcp/services`): *not connected*, *waiting for the sign-in*, *wants a sign-in*, **access expired or revoked** (tokens kept, the service refuses them: **Reconnect**), *connected* with its tools, *not answering* (**Try again**). For a signed-in service, whether the access **renews by itself** (a refresh token) or **when it ends**, and since when it is connected. Never a token.
5. **No browser.** The page opens the link in a new window (the desktop app hands it to the system browser, ADR-020) and keeps it on screen, with *Open the sign-in page*, *Copy the link* and *Cancel*: a computer without a default browser, or where it failed to open, can still finish. When the window gets the focus back the page reads the state again.
6. **Where the page is not on a key store** (Docker without a vault, a browser install), it says that a sign-in lasts until ÆHub closes.

### 2. Google through MCP
- Gmail, Drive, Calendar, Docs, Sheets and Tasks are entries of the same list, with the same Connect and the same rules.
- The first Google Connect answers 428, and the page shows a guide: Google's one-page *Personal mode* setup (it enables the Workspace APIs and MCP services and creates the client; `clientType=desktop` in the desktop app, whose loopback port changes at every start and which only a Desktop client accepts; `web` elsewhere, with the return address to register shown), then the client ID and secret pasted on the page (`PUT …/google-client`, owner only). They live in the keyring or the vault (`AEHUB_MCP_GOOGLE_CLIENT`); the audit names the client id, never the secret. Without them, the `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET` keys of ADR-046 serve.
- The SDK is given that client as pre-registered information (`client_secret_post`), so it registers nothing; the sign-in page asks Google for offline access (`access_type=offline`, `prompt=consent`), without which Google gives no refresh token.
- The Google card of ADR-046 (the `google` skill) stays as it is; the MCP servers are the new way, with Google's own tools.

### 3. Tokens across restarts
- With the tokens the key store now keeps `expires_at` (the time the access token ends) and `signed_in_at`.
- The silent provider (`mcp_oauth.provider`) sets the SDK's expiry from `expires_at` when it loads the tokens, so an expired access token is renewed with the refresh token before the first request. Tokens kept by 1.0.2, without that time, are renewed once.
- A renewal that fails (the owner revoked ÆHub on the service) leaves the state *access expired or revoked*; a run never opens a page (ADR-086 unchanged).

### 4. Registration as the specification asks
- Dynamic registration states `application_type`: `native` when the return address is on this computer, `web` otherwise.
- Client ID Metadata Documents are not used yet: they need a public https document for ÆHub, with every return address it may use. Every listed service except Google still offers dynamic registration; when the first drops it, ÆHub publishes the document and passes its address to the SDK (`client_metadata_url`, already in the SDK).

### 5. The MCP specification of July 2026 (2026-07-28)
Asked by the owner after the first version of this ADR: the MCP client follows the July 2026 revision, keeping everything above.

| July 2026 | In ÆHub |
|---|---|
| No `initialize` handshake, no session: `server/discover`, version and capabilities in every request's `_meta`, `Mcp-Method`/`Mcp-Name` headers, `resultType` | The MCP SDK (≥ 2.3) in `auto` mode: it discovers, and falls back to the handshake with a server of before July. The version agreed is kept per server (`protocol` in `GET /api/tools` and in Connections: "MCP 2026-07-28") |
| `x-mcp-header`: tools with invalid annotations dropped; valid ones mirrored as `Mcp-Param-*` | Dropped by the SDK at listing. Every call opens its own connection (ADR-033), so the tool's checked listing is given to it (`mcp_protocol.known_listing`): the headers go out without listing the server again |
| Clients SHOULD validate structured results against `outputSchema`; `$ref` only inside the schema | The output schema is checked at listing like an input schema (size, depth, references inside itself, regexes that cannot run for ever: ADR-094); a hostile one refuses its tool. Results are validated against that checked schema, never one sent later; a result that breaks it is an error the model reads |
| `input_required` (multi round-trip requests, replacing server-initiated elicitation) | No form or page can be shown during a run: the call fails with a sentence that says so. Google's `/mcp/v1self` endpoints need none |
| Credentials bound to the issuer (SEP-2352); `iss` checked (RFC 9207); `application_type` (SEP-837) | The SDK binds registered clients; the Google client is bound to `https://accounts.google.com/` (`Service.issuer`) and never presented to another authorization server; `iss` from the callback goes to the SDK (ADR-086); `application_type` as in decision 4 |
| Dynamic registration deprecated in favour of Client ID Metadata Documents | Opt-in: `AEHUB_MCP_CLIENT_METADATA_URL`, the https address where the owner published the document `scripts/mcp_client_metadata.py` prints (loopback return addresses match any port, RFC 8252 §7.3). Every provider offers it; the SDK uses it where the authorization server supports it and registers dynamically elsewhere |
| Roots, Sampling, Logging, HTTP+SSE deprecated; `ping` removed | Never used by ÆHub: nothing to remove |

Errors under the SDK's task groups reach the model as the first error inside, not "unhandled errors in a TaskGroup".

### Unchanged
- Every MCP tool starts at **high** risk and asks for approval on every call; the floor of ADR-091 applies; outputs are untrusted; the hidden-text and regex checks of ADR-094 apply to the new servers too.
- Only https, or http to this computer; every connection through the pinned proxy.
- The allowlist and the per-server Sign in/Sign out of ADR-086 stay in TOOLS → Boundaries, for an advanced setup.

## Consequences
- Connecting a service is one button and a sign-in on its site; Google asks once for the owner's client, then is one button per service.
- A cancelled or failed connection leaves no trace in the allowlist or the key store; the audit still records the allowlist change and its reversal.
- After a restart, a signed-in service keeps working while its refresh token does.
- **Tests:**
  - `tests/desktop/test_desktop_mcp_connect.py` (Windows and Linux CI), against a real MCP server with its own authorization server (`tests/desktop/mcp_auth_server.py`), as the desktop app runs: Connect end to end (allowlist, native registration, the page that sends back to the window, tools at high risk); a server open to all; refused, cancelled, expired and failed-to-start sign-ins; Connect pressed twice without a browser (old link dead, new link opened later works, clean-up kept); an access token expired while closed (renewed, no new sign-in) and tokens from 1.0.2; a revoked sign-in (*expired*, then Reconnect); a sign-in without renewal showing its end; a Google-style authorization server without registration (428 before anything changes, the client stored and never audited, offline access asked, nothing registered); the catalog; tokens longer than Windows Credential Manager holds; the system's real key store (Windows Credential Manager on Windows; the Secret Service on Linux when present); no key store; Disconnect; owner only, ÆHub pages only, bad addresses; a fixed token.
  - `tests/desktop/test_desktop_mcp_july.py`: a July server used without a handshake (and the version shown); a server of before July falling back to the handshake, its tools working; a call that lists nothing again and validates against the schema checked at listing; hostile output schemas refused; `input_required` said in a sentence; a pre-registered client bound to its authorization server; the Client ID Metadata Document's address and the script that prints it. `tests/agent_engine/test_mcp_client.py` checks the agreed version is 2026-07-28;
  - `frontend/tests/mcpServices.test.tsx`: Connect and the kept link, Cancel, the return on focus, Reconnect and Disconnect, the Google guide (desktop and web client), memory only, an address refused.
- **To verify by hand with real accounts** (1.0.3 checklist): each listed service's sign-in, and Google with a Desktop client from Personal mode on the desktop app.
- **Residual:** Google's protected-resource metadata lists every scope of a service, and the SDK asks for all of them; the risk floor and approvals still gate each call. Asking for fewer scopes per service is a later choice.
- Threat model: T26 (MCP), T29.
