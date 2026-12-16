# ADR-107: Prices from LiteLLM

## Status
**Accepted** (2026-12-16). Roadmap point 8: model prices filled in by themselves from LiteLLM's public table, refreshed once a day; a price set by hand wins; an unknown price says "price unknown".

## Context
- ÆHub priced a model only with the owner's table (`AEHUB_MODEL_PRICES`). Any other model was priced with a deliberately high fallback (`AEHUB_DEFAULT_MODEL_PRICE`, 15/60 USD per 1M tokens) and flagged as estimated. SETTINGS warned for each such model. The only help was OpenRouter's price list, offered as placeholders.
- LiteLLM (MIT) keeps the providers' published prices in one public file, `model_prices_and_context_window.json`, about 6 MB with about 7,500 entries. Each entry names its provider (`litellm_provider`), its mode, and USD per token. Keys are bare for OpenAI and Anthropic, and prefixed for the others (`mistral/`, `groq/`, `gemini/`, `openrouter/`).

## Decision
- **Precedence.** `pricing.price_for` uses the owner's price first, then LiteLLM's, then the fallback (estimated). A LiteLLM price is not an estimate. A plan's model costs the plan, as before.
- **Per provider.** `price_catalog` keeps only the chat models of the providers ÆHub calls (openai, anthropic, mistral, groq, google → `gemini`, openrouter), keyed `provider:model`. A model is looked up under the provider the routing gives it, so a price is never borrowed from another provider. Local models have no published price.
- **On disk, whole.** The reduced table (`prices-litellm.json` in the data folder) is written to a temporary file and moved into place in one step. A download replaces it only when all of these hold:
  - it is a JSON object, at most 40 MB;
  - the numbers are in range (0 to 0.01 USD per token);
  - it has at least 20 chat models for these providers.

  Otherwise the state says `offline` or `unexpected` and the last good copy stays in use. A corrupt file on disk prices nothing until the next good download.
- **Once a day.** The app looks every hour and downloads when the copy is missing or a day old. Nothing is sent but the request for the public file. `AEHUB_PRICE_UPDATES=off` (SETTINGS → Prices) stops the downloads, and the copy on disk still prices. `AEHUB_PRICE_CATALOG_URL` reads the same table from a mirror. The tests serve it locally and turn the updates off everywhere else.
- **Routes.**
  - `GET /api/settings/prices`: the state, when the copy was taken, how many models, and the address.
  - `POST /api/settings/prices/refresh` (admin): Update now.
- **SETTINGS → Prices.**
  - An **In use** column per model: `$in / $out · yours`, `· LiteLLM`, *in the plan*, or **price unknown** (never the estimate).
  - A line saying when LiteLLM's prices were updated and how many models they cover, with a link to the source and **Update now**.
  - The "no price" warning now lists only the models with neither price.

## Consequences
- Most models need no price by hand. The budget counts their published price instead of the high fallback.
- A provider's price change reaches ÆHub within a day. A price set by hand stays until the owner removes it.
- LiteLLM's table is maintained by its community and can lag or be wrong. The owner's price is the way to correct it.
- **Tests**:
  - `tests/agent_engine/test_price_catalog.py`;
  - `frontend/tests/prices.test.tsx`;
  - `tests/desktop/test_desktop_prices.py`: real engine and PostgreSQL, the table served by the test, Chromium in Italian at 360 px and English at 1280 px. It covers:
    - the table read at start;
    - the owner's price winning;
    - "price unknown" and the warning only for it;
    - offline, error page, cut and wrong-shape updates keeping the copy;
    - the copy surviving a restart without a new download;
    - off;
    - the page.
