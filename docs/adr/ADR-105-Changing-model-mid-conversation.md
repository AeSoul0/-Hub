# ADR-105: Changing model in the middle of a conversation

## Status
**Accepted** (2026-12-16). Roadmap point 6: the model can change in the middle of a chat, and the conversation is handed over to the new one.

## Context
- The model was chosen only by role (SETTINGS → Models per role): every command of a conversation went to its role's chain. The owner could not ask a given model to go on with a conversation.
- The model input is rebuilt from the run's context on every turn (`model_input.build_input`, ADR-032), and the Context Manager (L0–L5, `agent_engine/context.py`) already fits the conversation into a budget: the recent episodes and the summary of the older ones (session memory, N3) go in L5. The budget is the smaller of `AEHUB_CONTEXT_BUDGET` and 85% of the smallest window among the chains.
- T3 Code (MIT) marks where the model changed by comparing a run's model with the previous run's (`apps/server/src/orchestration-v2/modelSwitch.ts`, `modelSwitchSince`) and budgets the history it hands to the new model (`ContextHandoffService.ts`). ÆHub takes those two ideas; no code of T3 Code is copied.

## Decision
- **The choice is per command.** `POST /api/orchestrator/ask` and `/listen` take `model` ("provider:model", empty for automatic). `command_model` (`agent_engine/routing.py`) refuses with 422 a provider that does not exist, a missing model and a model the Critic reviews with (the Critic stays independent of every model that implements, spec 4.1). The engine keeps it with the task (`task["model"]`), so a resumed run goes back to it.
- **It answers first, the chain follows.** `ModelRouter.provider_for(role, first)` builds the chain `[chosen, *role chain without it]`: the failover of the role is unchanged if the chosen model fails.
- **The handover.** Nothing new is stored: the Context Manager builds the context for the chosen model with `ContextBudget.for_model`, lowered to 85% of that model's window (`context_window`, `AEHUB_MODEL_CONTEXT`) when it reads less than the chains. The levels are cut as before (older first); the new message is never cut.
- **What the conversation shows.** The run records the model that wrote the answer (`worker_model`, from the failover provider's label) in its snapshot; `GET /api/conversations/{id}` returns it per turn (`model`, null for runs from before). The Nucleo writes a note when the choice changes in a conversation with lines (what goes over and that earlier files do not), and a past conversation shows a line where the model changed, measured from the previous turn that had one.
- **In the Nucleo.** A select beside CONVERSATION and HISTORY: Automatic (by role) and the models of the implementers' chains, once each, without the Critic's. It shows the model's own name, with the provider only when two entries share it; the full name is in its tooltip. The choice is kept per conversation in the browser (`localStorage`, `aehub.model.<conversation>`); a choice no longer in the chains stays visible, so what is on screen is what is sent.

## Consequences
- A conversation can go on with another model without losing what was said, within what the new model can read.
- Files attached to earlier messages are not sent again: the note says so.
- The choice is per browser, like the conversation itself.
- The select is narrow in the 300 px pane: long model names are cut, and the tooltip and the note in the conversation give them whole.
- **Tests**: `tests/agent_engine/test_model_switch.py`; `frontend/tests/modelChoice.test.tsx`; `tests/desktop/test_desktop_model_switch.py` (real engine and PostgreSQL, Chromium, Italian at 360 px and English at 1280 px: refusals on /ask and /listen before any model is asked; the chosen model answers first; a model with a 4,000-token window gets the conversation cut to it and the new message whole; the conversation records each answer's model; the picker, the note, the choice after a reload and the line in a past conversation).
