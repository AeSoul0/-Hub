# ADR-092: The owner's ChatGPT plan as a model provider

## Status
**Accepted** (2026-12-09). Requested by the owner: use the ChatGPT subscription instead of an API key, with the five-hour and weekly limits shown, as the Solomon project does. The Claude part is replaced by ADR-100: the owner's Claude plan through the Claude Code program they installed and signed in.

## Context
- **Two subscriptions, two answers.** The owner asked for ChatGPT and Claude subscriptions.
  - **OpenAI** has an official route, "Sign in with ChatGPT". Its docs are under [token sharing for open-source and locally hosted apps](https://developers.openai.com/siwc/token-sharing-open-source). A locally run app may send Responses API requests on the signed-in user's plan, with no client secret and no partner key. The first sign-in registers an OAuth client for the account (`client_id=dynamic_agent_client`); later sign-ins reuse the issued client id. The redirect is `http://127.0.0.1:<port>/auth/callback`: only the port may vary.
  - **Anthropic** allows subscription logins only in Claude Code and Claude.ai. Its terms say third-party developers may not offer Claude.ai login or route requests through Free, Pro, Max or Ultra credentials ([legal and compliance](https://code.claude.com/docs/en/legal-and-compliance)). Solomon reaches Claude by presenting itself as Claude Code: its client id, its headers, its billing shape. ÆHub does not do this. Claude stays on an API key (`ANTHROPIC_API_KEY`).
- **The dialect.** Requests on the plan go to `POST https://api.openai.com/v1/responses` with the plan's OAuth access token. OpenAI's preview limitations also apply:
  - every request is streamed with `store: false`;
  - `system` input items are refused, so instructions are sent instead;
  - sampling, output-limit, service-tier, prompt-cache-retention and `previous_response_id` fields are refused.
- **Pydantic AI already implements it.** Since 2.77 it has `pydantic_ai.providers.openai_chatgpt`:
  - the OAuth flow with PKCE, dynamic registration and ID-token checks;
  - the refresh, run once at a time and kept through an application-owned credential source;
  - a model profile that applies the dialect.

  ÆHub already pins 2.77, so no new dependency is needed.
- **The limits cannot be read.** The plan's five-hour and weekly limits apply: on Plus the five-hour limit is shared by every app, and on Pro only the weekly one applies. OpenAI documents no way for an app to read what is left. It sends `subscription_sharing_usage_limit_exceeded` (HTTP 429) when a request is refused, and points users to ChatGPT's own usage page, `chatgpt.com/settings/usage`.

## Decision

### A provider, `chatgpt`
- **Routing.** A role's chain can name `chatgpt:<model>`, like any other provider (`AEHUB_MODEL_ROLES`).
- **The model.** The adapter builds Pydantic AI's `OpenAIResponsesModel` on an `OpenAIChatGPTProvider`. The provider refreshes the access token before it expires and keeps the new one.
- **Failover.** If the plan is not connected, or it refuses a request, the chain moves to its next model.
- **No price.** Usage is recorded as `chatgpt:<model>` with cost 0, never estimated, so the plan does not eat the monthly budget. The configuration check asks for no price for these models.

### Where the tokens live
- `AEHUB_CHATGPT_PLAN` is one secret, a JSON document with:
  - the issued client id;
  - the access, refresh and ID tokens;
  - the granted scopes.

  It lives in the OS keyring (desktop app) or the encrypted vault (Docker), through `app.core.split_secret`. That module is the same parts-under-the-Windows-limit storage the MCP sign-in uses, now shared. The tokens are never in a file or in the database in clear.
- `AEHUB_CHATGPT_HOST_ID` is this installation's opaque `urn:uuid`, made once. It is sent as `ext_agent_host_id`.

### The sign-in

```mermaid
sequenceDiagram
    actor Owner
    participant Page as SETTINGS
    participant API as ÆHub API
    participant OpenAI as auth.openai.com
    Owner->>Page: Continue with ChatGPT
    Page->>API: POST /api/models/chatgpt/connect
    API-->>Page: OpenAI's page (PKCE, state, nonce, host id)
    Page->>OpenAI: the browser goes there
    Owner->>OpenAI: signs in, allows plan use
    OpenAI->>API: GET http://127.0.0.1:<API port>/auth/callback?code&state&client_id
    API->>OpenAI: code + verifier → tokens (ID token checked)
    API-->>Page: back to SETTINGS ?chatgpt=connected
```

1. **In the desktop app** OpenAI's page opens in the system browser (ADR-020). The sign-in ends there on a page that says to go back to the ÆHub window, and SETTINGS shows the plan as soon as the window has the focus again.
2. **Where it works.** The browser must reach the API at `127.0.0.1`. That holds for the desktop app, for Docker (port 3002) and through a Tailcat forward, but not from a codespace's public address: there the API refuses with an explanation.
3. **The callback is `/auth/callback`, outside `/api/`.** OpenAI fixes the path. The session cookie belongs to `localhost`, and the browser comes back to `127.0.0.1`. The one-time `state` of the attempt is what ties the callback to the owner; it expires after ten minutes.
4. **Plan use is a separate permission.** A sign-in that did not grant `chatgpt.tokens.use.direct` is kept, so its registration is reused. SETTINGS asks again with `prompt=consent`.
5. **Disconnect.**
   - The refresh token is revoked at the revocation endpoint OpenAI's discovery document names. If OpenAI does not confirm, the page says ÆHub can also be disconnected in ChatGPT's settings.
   - The tokens go; the client id and the host id stay.
6. **Audit.** Connecting and disconnecting are written to the audit chain (`chatgpt_plan.connect`, `chatgpt_plan.disconnect`); the tokens never are.

### The limits, as far as they can be known
- **A refused request.** When the plan refuses a request, the run moves to the chain's next model. SETTINGS shows the refusal and when it happened, with **Manage usage** (ChatGPT's usage page). The codes are:
  - `subscription_sharing_usage_limit_exceeded`;
  - `subscription_sharing_user_not_eligible`;
  - `subscription_sharing_usage_unavailable`;
  - `subscription_sharing_invalid_user`.

  A later request that goes through clears the notice.
- **Usage headers.** If an answer carries `x-codex-primary-*` or `x-codex-secondary-*` usage headers, SETTINGS shows the five-hour and weekly bars from them, with the time they were reported. OpenAI's docs for this route do not document them, so the bars may never appear. They are an addition, not the source of truth.

### The interface
SETTINGS → **ChatGPT plan**, following OpenAI's guidelines:
- **Continue with ChatGPT**;
- once connected, "Using ChatGPT plan · <email>", where the token is kept, and plan use allowed or not;
- the limits, **Manage usage** and **Disconnect**;
- the first time, a short dialog: "You're using your ChatGPT plan".

The role editor offers the provider once it is connected, with the plan's own model list (`GET /api/settings/provider-models/chatgpt`).

## Consequences
- The owner can run ÆHub on the ChatGPT plan with no API key and no per-token bill, within the plan's limits, and fall back to a keyed model when they run out.
- Claude subscriptions are not supported, by Anthropic's terms.
- **Tests** (`tests/agent_engine/test_chatgpt_plan.py`) run Pydantic AI's flow and provider for real, with OpenAI's token endpoint and API replaced by their answers. They cover:
  - the first and repeat sign-in URLs;
  - the callback, the one-time state, a refused sign-in, an address that is not loopback, a foreign origin;
  - storage, disconnect and audit;
  - a streamed request with `store: false` and no refused fields, at cost 0, with its usage headers;
  - a refused request remembered;
  - the model list;
  - the configuration check.
- **Still to verify with a real account.**
  - **Tool declarations.** OpenAI's preview notes say function tools are "grouped in namespaces or supplied as additional tools". Pydantic AI sends them as plain function tools, as its provider does for this route.
  - **Headers.** Whether usage headers are sent at all.
