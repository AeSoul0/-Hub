# ADR-088: MCP and sandbox boundaries after the review of 2026-12-04

## Status
**Accepted** (2026-12-04). It comes from an external static review of `main` at `044bfa3`. Every item was checked against the code first: some held, one was already done, and one was intended.

## Context

| Item of the review | What the code showed |
|---|---|
| P0 MCP DNS/SSRF gap | **True.** `_check_host` skipped the DNS check for the server's own host, and for other hosts the check and httpx's own resolution were two lookups: a name could answer «public» to the check and «private» to the connection |
| P0 Docker socket of the sandbox service | **Mostly done** (ADR-062): the service builds the one `docker run` itself and takes only code, kind and timeout; a token in constant time; an internal network, no port, no secrets. Missing: containers a crash of the service leaves behind were never removed |
| P1 discovery budget | **True.** Each answer was capped at 4 MB, but a listing of 20 pages could reach about 80 MB, with no cap on the number of tools |
| P1 schema structure | **Partly true.** Schemas were capped at 32 KB; but 32 KB can hold thousands of nesting levels (a `RecursionError` in `json.dumps` or the validator), and a remote `$ref` was not refused |
| P1 concurrent OAuth renewal | **True.** Every connection made its own SDK provider: two calls that both found the token expired could spend the same rotating refresh token, and the second renewal would sign the owner out |
| P1 desktop jobs skipped | **Intended.** `desktop-windows` and `desktop-release` run on demand or on a release tag with `DESKTOP_RELEASE=on`; the owner put the Tauri app and the installer on hold |
| P2 performance, end-to-end tests, observability | Already present: the performance gate (ADR-076), the browser smoke test from command to approval, the flight recorder with `run_id`. Not changed now |

## Decision

1. **Pinned MCP connections** (`skills/mcp_bridge.py`).
   - Every request whose host is not on this computer goes through the pinned proxy (`core/pinned_proxy.py`, the browser's since ADR-061). The proxy resolves the name once, checks every address, and connects to the checked address. HTTPS goes through CONNECT, so SNI and the certificate stay those of the name.
   - The server's own host is checked like any other: allowlisting a name does not make every address it may resolve to safe. Only a server on this computer talks to this computer, directly.
   - `_check_host` keeps its check before the request, for a clear error; the proxy's check at connection time is the guarantee.
   - Redirects stay unfollowed (`create_mcp_http_client`'s client).
2. **A budget for the whole listing of one server**: `MAX_DISCOVERY_BYTES` (8 MB over every page), `MAX_TOOLS_PER_SERVER` (128), `MAX_DISCOVERY_PAGES` (20) and the existing `LIST_TIMEOUT_SECONDS`. Past any of them the listing raises `DiscoveryTooLarge` and the server keeps no tool: a partial list is never shown as complete.
3. **Schema structure**: a schema nested deeper than `MAX_SCHEMA_DEPTH` (24), or with a `$ref`/`$dynamicRef` that does not start with `#`, is refused. The walk is iterative and runs before anything recursive (`json.dumps`, the validator).
4. **One OAuth provider per server** (`skills/mcp_oauth.py`). The SDK renews tokens under its provider's lock, so connections that share the provider renew once. The provider is kept per server and event loop, dropped on sign-out and when a new sign-in brings new tokens.
5. **Sandbox leftovers** (`workers/sandbox.py`, `workers/sandbox_service.py`). Every sandbox container carries the label `aehub.sandbox=1`. At its start the service lists the containers with that label and removes them; only ids Docker printed are passed to `docker rm -f`, and no other container of the computer is touched.

## Consequences

- An https MCP server on a private address (for example a home server on the LAN) is now refused, as an internal host would be. That is the point of the check; a server on this computer still works over http.
- `tests/security/test_mcp_hardening.py`:
  - a connection reaches the checked address;
  - DNS rebinding (public for the check, private for the connection): the proxy refuses with 403 and the private server is never reached;
  - the server's own host is checked;
  - the per-connection budget stops a series of answers each under the per-answer cap;
  - a listing with too many tools, or one that pages forever, is refused whole;
  - deep schemas (also 5000 levels) and remote `$ref` are refused, local `#/$defs` accepted.
  - **Mutation test:** with every request sent directly, the rebinding test reaches the private server and fails.
- `tests/agent_engine/test_mcp_oauth.py`: two concurrent calls with an expired token renew once, through a slow token endpoint, and both succeed with the new token; a new sign-in and a sign-out drop the shared provider.
- `tests/security/test_sandbox_limits.py`: the label on every container; the cleanup removes only labelled ids and survives a missing Docker; the service cleans up before it serves.
- **Residual risk, unchanged:** the sandbox service holds the Docker socket. A dedicated or rootless Docker daemon would narrow it further; it is a deployment choice of the owner's PC, and Docker Desktop on Windows has no rootless mode.
