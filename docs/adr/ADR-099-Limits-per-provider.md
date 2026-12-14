# ADR-099: Limits per provider

## Status
**Accepted** (2026-12-13). Requested by the owner: see, in the app, what is left of every provider in use. The ChatGPT plan's five-hour and weekly limits from OpenAI's endpoint, the credit left from each pay-as-you-go provider's endpoint, and the Claude subscription through Anthropic's official Python SDK.

## Context
Checked on the providers' documentation in December 2026. Only official sources count: no scraping and no internal endpoints.

| Provider | Official way to read what is left | Source |
|---|---|---|
| ChatGPT plan | **None.** OpenAI's token-sharing docs name no endpoint for the five-hour and weekly limits. They say to link ChatGPT's usage page. The Codex CLI's `chatgpt.com/backend-api/wham/usage` is an internal ChatGPT backend, and those docs say plan-usage apps must not call `backend-api`. | [Accounts and sessions](https://developers.openai.com/siwc/token-sharing-open-source/profiles-and-sessions) |
| OpenRouter | `GET /api/v1/key`, with the same key: the key's limit, `limit_remaining`, usage (also daily, weekly, monthly). The account's total, `GET /api/v1/credits`, needs a management key. | [Get current API key](https://openrouter.ai/docs/api/api-reference/api-keys/get-current-key), [Get remaining credits](https://openrouter.ai/docs/api/api-reference/credits/get-remaining-credits) |
| Anthropic (API key) | **No credit balance** endpoint (feature requests closed as not planned). The `anthropic-ratelimit-*` headers of every answer give requests and tokens per minute, with their reset. | [Rate limits](https://platform.claude.com/docs/en/api/rate-limits) |
| Claude subscription | **Not usable** by ÆHub (ADR-092: Anthropic's terms). The Python SDK has no method for Pro/Max limits. | ADR-092 |
| OpenAI (API key) | **None** for the credit left; the Usage and Costs APIs need an admin key and give spend, not what is left. | |
| Groq, Gemini | **None**; their consoles show usage. | [Groq billing FAQ](https://console.groq.com/docs/billing-faqs) |

## Decision
- **One route, `GET /api/settings/provider-limits`** (`app.llm_config.provider_limits`). It returns one line per provider that can be called: its key is set, or the plan is connected. Local models have no limits and are not listed. Answers are cached for 60 seconds, and `?refresh=true` asks again.
- **Each line** has a state: `ok`, `unavailable` (no official way to know), `offline`, `unauthorized` (key refused or expired), `signed_out`, `limited` (the plan refused a request) or `unexpected` (an answer ÆHub cannot read). It also has a reason code, and the credit, the windows or both. A number is never guessed. A value that does not parse is left out.
- **ChatGPT plan**: the windows OpenAI's answers carry (`x-codex-*`, ADR-092), when they do. Otherwise "not available", with **Manage usage**. A refused request or an ended sign-in comes first.
- **OpenRouter**: `GET {OPENROUTER_BASE_URL}/key` with the key the models use. A key with no limit shows its usage; it says that the account's credit needs a management key.
- **Anthropic**: the adapter builds the official SDK's `AsyncAnthropic` on an HTTP client (Pydantic AI's own) that keeps the rate-limit headers of each answer. The credit is "not available".
- **OpenAI, Groq, Gemini**: "not available".
- **Keys** come only from where the models read them (keyring, ADR-020), and go only to their own provider. Nothing is sent anywhere else.
- **SETTINGS → Limits per provider**, below the ChatGPT plan, with **Check again**.

## Consequences
- The owner sees in one place what each provider says, and where a provider says nothing, a plain "not available" instead of a guess.
- If OpenAI or Anthropic publishes an endpoint later, it replaces the "not available" line of that provider.
- **Tests**:
  - `tests/desktop/test_desktop_provider_limits.py`, on Windows and Linux: offline (a closed port, a server that never answers), a refused or expired key, a provider with no endpoint, unexpected answers (error pages, not JSON, other shapes, impossible numbers, unreadable headers), an unreadable keyring, a key pasted with a new line, the official Anthropic SDK for real, the cache and the route;
  - `frontend/tests/providerLimits.test.tsx`: the card.
