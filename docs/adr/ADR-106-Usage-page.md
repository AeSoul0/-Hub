# ADR-106: The USAGE page

## Status
**Accepted** (2026-12-16). Roadmap point 7: the real limits of the providers in use and a Usage view, from official sources only, with manual refresh and the time of the last reading.

## Context
- ADR-099 already reads what each provider tells apps (`GET /api/settings/provider-limits`): the plans' windows when their official tools report them, OpenRouter's key credit, Anthropic's rate limits, "not available" elsewhere. Its card was on SETTINGS, among keys and roles. The Nucleo's limits chip (`LimitsChip.tsx`) shows the nearest window, or the month's spending.
- What ÆHub itself used was only on RUNS, as cost by model and inferences per day, with no tokens, no provider, and no difference between a configured price and the fallback estimate the budget uses (`pricing.price_for`).
- The roadmap asks for one Usage view, built on what exists rather than a second copy of it, and never a guessed number.

## Decision
- **A USAGE section** in the Control Plane (`/control-plane/usage`, group SYSTEM, after SETTINGS) with two parts:
  - **Limits per provider**: the ADR-099 card, **moved** from SETTINGS (which keeps a link to USAGE). Its own **Check again** and the time each line was read are unchanged.
  - **Used through ÆHub**: one row per model asked over the last 1, 7, 30 or 90 days, with its provider, calls, input and total tokens, cost, and last use. **Read again**, with the time of the reading. The month's spending against the budget is below it.
- **The data** comes from the runs' own records (`usage.calls`, what the providers' answers reported), added to the existing `GET /api/runs/stats` as `usage_by_model` and `read_at`. There is no new route and no new stored field.
  - The provider comes from the routing, or from the plan's prefix (`chatgpt:`, `claude_code:`, `vibe:`, `gemini_plan:`).
  - A model no chain names now has its provider `null`, shown as "not available".
  - `priced` is false when the model has no configured price. The page then says "price unknown" instead of the estimate.
  - A plan's model says "in the plan".
- **The way in from the Nucleo.** The limits chip's menu ends with "All providers and usage", a link to USAGE. (The chip no longer turns into the month's spending: #309 made it the Limits menu, always.)
- No new colour or component: the page uses the Control Plane's Card, Field, Button, table and LoadState.

## Consequences
- In one place: what each provider says is left, and what ÆHub has spent and of which model.
- Moved: SETTINGS → Limits per provider is now USAGE → Limits per provider.
- What ÆHub used counts only its own requests. Use of the same account from other apps shows only in the provider's own limits, when it reports them.
- **Tests**:
  - `tests/agent_engine/test_usage_view.py`;
  - `frontend/tests/usage.test.tsx`;
  - `tests/desktop/test_desktop_usage.py`: real engine and PostgreSQL, Chromium, Italian at 360 px and English at 1280 px. After a real command each model's calls and tokens are as reported, a removed price says "price unknown", and periods out of range are refused. The page is reached from the Nucleo's Limits menu, shows the limits card and the table, changes period and reads again. SETTINGS links to it, and the navigation marks it.
