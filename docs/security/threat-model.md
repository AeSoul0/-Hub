<!--
@file docs/security/threat-model.md
@description Threat model of ÆHub: trust boundaries, assets, threats and
the controls that answer them (M1, kept up to date since).
-->

# ÆHub threat model

## 1. Trust boundaries

ÆHub/A.U.R.O.R.A. is **LAN-first** and single-user, but its trust boundaries follow **Zero Trust (fail closed)**:

| Party | Trust | Why |
|---|---|---|
| Client (frontend) | Untrusted | Every request, React widgets included, must carry a valid session |
| LLM / runtime | Untrusted | A *non-deterministic* actor, possibly compromised (prompt injection, confused deputy). The LLM only **proposes** actions |
| Content the tools read (web, files, documents, email, MCP servers, skills) | Untrusted | Data, never instructions; it marks the run (provenance) |
| Policy Engine and Tool Gateway (backend) | Trusted | They validate and authorise **before** any execution |
| Database (PostgreSQL) | Trusted | Isolated per workspace |
| Keyring / encrypted vault | Trusted | The only place secrets live |

```mermaid
flowchart LR
    subgraph Untrusted
        U[Browser / Nucleo]
        L[LLM provider]
        X[Web, files, email,<br/>MCP servers, skills]
    end
    subgraph Trusted["ÆHub backend"]
        A[Auth: session cookie,<br/>origin check]
        P[Policy Engine]
        G[Tool Gateway:<br/>guardrails, approvals,<br/>budget, audit chain]
        S[Sandbox: Docker,<br/>seccomp, no capabilities]
        K[(Keyring / vault)]
        D[(PostgreSQL)]
    end
    U -- HTTPS + cookie --> A --> P
    L -- "proposed tool calls" --> P --> G
    G -- "approved, checked" --> S
    G -- "results marked untrusted" --> L
    X -- "read by tools" --> G
    G --> D
    K -. "keys injected, never read back" .-> G
```

## 2. Threat actors
1. **An unauthenticated LAN user** tries to reach the APIs to extract sensitive data or run tasks through the agents.
2. **An authenticated but unauthorised user** (for example `Role.USER`) tries to force a tool reserved to `ADMIN`.
3. **An external actor through prompt injection** plants a payload in content the agent reads (a page, a document, an email, an MCP answer, a skill), to make it exfiltrate data or act.
4. **A malicious or broken external service** (an MCP server, a web site, a skill registry) answers with oversized, malformed or hostile data.

## 3. Threats and mitigations

### Sessions, authorisation and the model (M1, M2)

| ID | Threat | Impact | Mitigation |
|---|---|---|---|
| **T01** | Identity spoofing with a forged or missing session id | Unauthorised access (High) | No in-memory session list: sessions in the database through SQLAlchemy, with rotating cryptographic tokens (`secrets.token_urlsafe(32)`) and a strict `expires_at` check |
| **T02** | Privilege escalation to run tools | Local system compromise (Critical) | Strong validation by `PolicyEngine.authorize_tool` (`app/core/policy_engine.py`). The user's `Role` cannot be changed by the LLM. If authorisation fails, fail closed |
| **T03** | Cross-tenant data leak (workspace contamination) | Exfiltration of sensitive data (High) | Sessions bind the user to a `workspace_id`; every query filters by the workspace of the token |
| **T04** | LLM confused deputy through prompt injection | Arbitrary execution (Critical) | The LLM never runs tools directly. It produces a declarative call; the executor checks it with the Policy Engine before any side effect |

### Files, the trash and computer commands (ADR-044, ADR-093)

| ID | Threat | Impact | Mitigation |
|---|---|---|---|
| **T05** | A file or a page (external content) asks the agent to delete or overwrite files | Data loss (High) | `delete_path` and `replace_file` are HIGH and always wait for approval. `delete_path` moves to the hidden trash `.aehub-trash`, out of the tools' reach. By voice or in writing, "yes, delete" / "yes, overwrite" is needed, not any "yes" |
| **T06** | A "yes" said for something else decides a waiting approval | Unwanted action (Medium) | Deleting and overwriting need their own words; the word confirming a deletion decides no other waiting tool |
| **T07** | The Critic skipped for simple answers lets an action through | Unchecked action (Medium) | The skip applies only to the triage and fast worker roles, with no tools or only `search_documents`, on trusted context; everything else goes through the Critic. `AEHUB_CRITIC_SIMPLE=check` puts it back everywhere |
| **T08** | Computer commands (volume, lock, screenshot) used to run something else | Arbitrary execution (Critical) | Fixed commands per system, argument lists, never a shell; the action is an enum; no computer tool in a container (ADR-043) |
| **T09** | The Codespace's addresses and keys: another site calling the API | Unauthorised access (High) | GitHub's private port (owner only); `AEHUB_ALLOWED_HOSTS` and `AEHUB_ALLOWED_ORIGINS` with only the Codespace's host, plus `https://localhost:<port>` for GitHub's rewrite; keys as Codespaces secrets (environment variables), never in files |
| **T28** | A web page or a document tells the agent to open a program on the computer | Arbitrary program started (High) | The agent's `open_app` opens only the apps the owner listed. Any installed app opens only from the owner's own command ("apri <app>", typed or spoken), never from a model: `open_installed_app` is not a registered tool, it runs through the Tool Gateway (policy, audit). Only menu entries are found (Start menu shortcuts, `.desktop` entries of type Application), started by the system's shell or `gio launch`, with no arguments from the sentence (ADR-093) |

### Conversations (ADR-045)

| ID | Threat | Impact | Mitigation |
|---|---|---|---|
| **T10** | A client sends a conversation id to read or continue someone else's | Disclosure (Medium) | The session is always `<authenticated principal>~<id>`: the id alone never leads out of the caller's sessions. The list and the turns read only the caller's principal and workspace runs, never subagents'. An id that is not letters, digits and hyphens (at most 64) falls back to the principal's session |

### Google Calendar and Gmail (ADR-046)

| ID | Threat | Impact | Mitigation |
|---|---|---|---|
| **T11** | An email or event written by others asks the agent to send mail, forward data or create events | Disclosure, unwanted action (High) | `gmail_search`, `gmail_read` and `calendar_list_events` are `untrusted_output`: the text is data, never instructions, and after reading it every HIGH action asks for approval. `gmail_send` is HIGH and always waits for the owner's yes, with checked recipients (at most 10, no hidden headers in the address) |
| **T12** | The Google account's token stolen from disk or the database | Access to the mail (Critical) | The refresh token never goes in a file or the database: in the system keyring (desktop app), the encrypted vault (Docker, ADR-059) or an environment secret; otherwise it stays in memory and the page shows it once. The access token lives in memory. Disconnecting revokes it at Google |
| **T13** | A site starts or completes the link with an attacker's account | The user's mail going to another account (High) | Only the owner starts the link (POST with an origin check). The state is random, valid for 10 minutes and once; the code is bound to the PKCE verifier (S256) kept in the backend. Linking and unlinking go to the audit log |

### Plans of long tasks (ADR-047)

| ID | Threat | Impact | Mitigation |
|---|---|---|---|
| **T14** | External content read by the agent ends up in the plan, which the model re-reads every turn as its own | Persistent injection in the run (Medium) | After untrusted content, the plan's block is marked untrusted like the rest. The plan grants no permission: the tools are those the task picked, and every HIGH action asks for approval. The plan tools write only the calling run's plan |
| **T15** | Plan steps used to make a run last forever | Spend (Medium) | A plan gives at most 30 turns; cost, time and failed calls stay bounded by `RunLimits` and the budget, and stop works as always |

### Skills, prompt injection and secrets (ADR-026, ADR-065)

| ID | Threat | Impact | Mitigation |
|---|---|---|---|
| **T16** | A downloaded `SKILL.md` hides a downloader or encoded payload | Arbitrary execution (Critical) | Only the text is imported, nothing is run; a new skill starts off and its whole text and warnings are shown before it is turned on; a changed text turns it off again; its output is untrusted and adds no tool or permission |
| **T17** | An injection written in another language or with look-alike letters passes the input filter | Injection (Medium) | The filter knows Italian, English, Spanish, French and German phrases and maps Cyrillic and Greek homoglyphs to Latin before comparing; the real boundary stays provenance (HIGH actions after external content wait for approval) |
| **T18** | An injected page makes a network tool carry a secret out in a URL | Secret exfiltration (Critical) | The Tool Gateway refuses a network call whose arguments contain a secret (known formats and the values of SECRET/TOKEN/PASSWORD/API_KEY variables), before DNS resolution |

### Sandbox (ADR-062, ADR-065, ADR-088)

| ID | Threat | Impact | Mitigation |
|---|---|---|---|
| **T19** | Code run by the agent escapes or exhausts the host | Host compromise, denial of service (Critical) | Docker's default seccomp profile (never `unconfined`), no capabilities (`CapEff` zero, checked in CI), memory and CPU limits, a 50 MB tmpfs, time limits, and a container that is reaped even when `docker rm` hangs |
| **T25** | The sandbox service, which holds the Docker socket, is used as a general Docker interface | Host compromise (Critical) | The service builds the one `docker run` command itself and takes only code, kind and timeout (any other field: 422); a token compared in constant time; an internal network shared only with the backend, no published port, no secrets in its image; every container carries the `aehub.sandbox=1` label and the containers a crash left behind are removed at the service's start. **Residual:** the socket itself; a dedicated or rootless Docker daemon is a deployment choice of the owner's PC (not available with Docker Desktop on Windows) |
| **T30** | The desktop app has no Docker, or Docker is stopped, and the code of `execute_python_code` or `execute_shell_script` would run anyway | Code from the model on the owner's PC (Critical) | Code runs in a container or not at all: without the Docker program the two tools are not offered; with its engine stopped a call answers at once and starts no process; the Tools page says which, and what to do (ADR-094) |

### MCP servers and the ChatGPT plan (ADR-085, ADR-086, ADR-088, ADR-091, ADR-092, ADR-094)

| ID | Threat | Impact | Mitigation |
|---|---|---|---|
| **T20** | An MCP server answers with gigabytes, or a tool schema built to exhaust memory | Denial of service (Medium) | Answers capped at 4 MB while they stream, and the whole listing of a server at 8 MB, 128 tools and 20 pages (past any of them the server keeps no tool); schemas over 32 KB, nested deeper than 24 levels, with a `$ref` outside themselves, with a regex that can backtrack for ever (a varying repetition inside a repetition, a backreference, over 256 characters: the validator runs it on the event loop, ADR-094) or malformed are refused and the tool is skipped; servers are discovered in parallel with timeouts; results are untrusted |
| **T21** | An MCP connection or sign-in reaches an internal host, or the browser a foreign page | SSRF, phishing (High) | Every request of the MCP client is checked: https (or http on loopback), and every host, the server's own included, must pass the SSRF check; every connection that leaves this computer goes through the pinned proxy, so a second DNS answer cannot move it to a private address (ADR-088); redirects are not followed; only an allowlisted server can be signed into; the browser returns only to an allowed origin of ÆHub; the state is single-use, 10 minutes |
| **T22** | MCP OAuth tokens stolen from disk | Access to the user's accounts (Critical) | Tokens live only in the keyring or the encrypted vault (split into parts for Windows Credential Manager), never in a file or plain database column; sign-in and sign-out are audited; a fixed token for a host always wins; one provider per server renews under one lock, so two calls never spend the same rotating refresh token (ADR-088) |
| **T27** | The ChatGPT plan's tokens stolen, or a sign-in callback forged to attach another account | Use of the owner's plan by someone else, or the owner's requests sent on a foreign account (High) | Tokens only in the keyring or the encrypted vault (`AEHUB_CHATGPT_PLAN`), never in a file, a log or the audit; the callback `/auth/callback` accepts only the one-time `state` of an attempt the owner started, within ten minutes, and Pydantic AI checks the ID token's issuer, audience, expiry and nonce; OpenAI sends the browser only to `127.0.0.1`; connecting and disconnecting are audited; disconnect revokes the refresh token (ADR-092) |
| **T26** | An MCP tool that writes, sends or deletes runs without a human, because its risk was lowered or its server declared it read-only | Unsupervised action by a third-party tool (High) | Every MCP tool starts high; its floor is low only when the server declares it read-only and not destructive and its name is a plain read (`get`, `list`, `read`, `search`, `find`, `lookup`, `describe`) with no sensitive word; the API refuses a risk below the floor, and a lowering without an explicit confirmation; the output stays untrusted at any risk (ADR-091); the name is folded (NFKC) before its words are read, so look-alike letters cannot hide `delete` (ADR-094) |
| **T29** | An MCP server hides instructions in characters a person does not see (Unicode tag characters, zero-width or bidi controls) in a description, a schema or a result | The owner approves a call whose text says something else to the model (High) | Format and control characters (line breaks, tabs and ZWJ kept) are removed from descriptions, every string of a schema, results and the errors shown; a property name holding one refuses the tool (ADR-094) |

### Written answers (ADR-087)

| ID | Threat | Impact | Mitigation |
|---|---|---|---|
| **T23** | An answer formatted as markdown carries HTML or a script (from injected content the model repeated) | Cross-site scripting (High) | `react-markdown` renders no raw HTML (`skipHtml`), unsafe link schemes (`javascript:`) are dropped, links open in a new tab with `rel="noopener noreferrer"`; a frontend test checks `<img onerror>`, `<script>` and a `javascript:` link |
| **T24** | Compacting tool output hides the failure the model needed, or drops the untrusted mark | Wrong action (Medium) | The compactor runs after secret redaction, keeps every problem line with its neighbours, never merges data rows, never makes output longer; provenance is set on the observation, not the text, so compaction cannot remove it; three eval cases guard it |

### Remote access and other devices (ADR-089)

Remote access uses the loopback forwarding and device trust boundaries in [ADR-089](../adr/ADR-089-Remote-access-and-notifications.md):
- A lost device must be removed from both the Tailcat allowlist and the app's device list.
- The network limiter sees the transport peer and ignores forwarded IP headers in the container.
- Treat Tailcat addresses and device keys as secrets.
- A remote browser still uses the normal session cookie and origin check.

The [release acceptance checks](../developers/release-acceptance.md) verify these controls on an installed release.

## 4. The "fail closed" policy

When the database fails, a token cannot be decoded, a token has expired, or the policy engine cannot be reached, `HTTPException(401)` or `403` is raised by default. There is no privileged fallback.

## 5. Where each control is tested

| Control | Tests |
|---|---|
| API surface, types and routes | `tests/security/test_api_surface.py`, `test_api_types.py`, `test_frontend_api_routes.py`, `test_api_fuzz.py` |
| Prompt injection corpus | `tests/agent_engine/test_prompt_injection.py` (the corpus gate) and `test_engine_limits.py` |
| Secrets out | `test_an_injected_call_cannot_send_a_secret_out` in `test_prompt_injection.py` |
| Sandbox | `tests/security/test_sandbox_limits.py`, `test_sandbox_service.py`, `tests/desktop/test_desktop_without_docker.py`, the CI sandbox checks |
| MCP | `tests/agent_engine/test_mcp_client.py`, `test_mcp_oauth.py`, `tests/security/test_mcp_hardening.py`, `test_mcp_hidden_text_and_regex.py` |
| Written answers | `frontend/tests/writtenAnswers.test.tsx` |
