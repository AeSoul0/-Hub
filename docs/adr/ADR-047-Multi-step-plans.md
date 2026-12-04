# ADR-047: Multi-step plans for long tasks (N7)

## Status
**Accepted** (2026-11-27; Roadmap 2, item N7)

## Context
- A run had 10 turns and 20 tool calls. A long task («find the invoices, summarise them, write the report») ran out of turns halfway, and a run stopped by an approval or by a Critic retry started again without knowing where it was.
- The Nucleo showed the run's events, not the task's steps.

## Decision
1. **The plan lives in the run's state** (`worker_context["plan"]`). It is saved with the run after every tool, so it is still there after an approval, a Critic retry or a restart.
2. **Two tools** (skill `plan`, LOW risk, through the Tool Gateway):
   - `plan_steps`: the model writes the plan, from 2 to 12 short steps. If it rewrites it, a step already done stays done.
   - `plan_step`: marks a step «in progress», «done», «failed» or «skipped», with a note on the result.
   - **Only in their own run:** outside a run they refuse, and they never write another run's plan.
   - **They are not idempotent:** a cached answer would skip the change.
3. **The model rereads it on every turn**, as a block of context level L1, with each step's state and «continue from step N».
   - After untrusted content the plan block is marked untrusted too.
4. **Every run sees the plan tools** (`tool_selection.ALWAYS_TOOLS`), because the task's text does not name them. They take no room from the tools the task picks and respect `AEHUB_DISABLED_TOOLS`.
5. **Limits:**
   - plan calls do not count toward the call limits, per turn and per run: only the work counts;
   - a run with a plan has 2 more turns per step, up to 30;
   - cost, active time, failed calls and budget stay those of `RunLimits`.
6. **In the Nucleo:**
   - every change is a `plan.updated` event;
   - the RUN panel shows the plan with each step's state («PLAN · 2/5»), the timeline «plan: N of M steps done»;
   - `GET /api/runs/live` and `GET /api/runs/{run_id}` give the saved plan, so it is still there after a reload, and the run's page shows it too.

## Consequences
- **The model writes the plan:** the description of `plan_steps` tells it when one is needed (more than about three calls, or several things to do). A simple question has none and nothing changes: it stays fast and the Critic can skip it as before.
- **A step is not a run of its own:** if the Critic asks for a retry, the model sees the steps already done and continues from there, but those steps' results are in the run's observations, not redone.
- **Not verified with a real model:** how often a small local model really writes a plan. The tests use a fake model.
