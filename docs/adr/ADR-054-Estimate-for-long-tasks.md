# ADR-054: The estimate for long tasks (Z4)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z4: "An estimate for long tasks: cost and time shown with the plan. Past a threshold chosen in SETTINGS, it asks before starting").

## Context
- A long task writes a plan of several steps (`plan_steps`, ADR-047), then works step by step. Before this decision the user saw the plan, but not what it would cost or how long it would take.
- The run's limits (maximum cost, active time) stop a task that overdoes it, but only once the cost is already spent. For an expensive or slow task the user wants to be able to say "no" first.

## Decision
1. **The estimate is made with the first plan** of a top-level run (`app/agent_engine/planning/plan_estimate.py`). By then the run has made its first model calls, so the cost and time of one call for this task, model and context are known:

   ```
   estimate = already spent + (steps × 2 + 2) × 1.5 calls × the mean cost and time of one call
   ```

   | Part | Why |
   |---|---|
   | 2 calls per step | The work and the step's mark |
   | 2 final calls | The answer and the Critic's check |
   | × 1.5 | The context grows with the steps' results |
   | 8 s per call | When the time is not measured yet |

   It is a rough figure and says so ("about"). It is not a limit: the run's limits still stop the run.
2. **It is saved in the plan** (`plan["estimate"]`, with `cost_usd`, `seconds`, `steps`) and travels with it: in the `plan.updated` event; in the run views (`LiveRun`, `RunDetail`) as `PlanEstimate`; after a resume, because the plan now survives a resume (`worker_context["plan"]`), which also fixes `plan_step` after an approval.
3. **Two thresholds in SETTINGS**, limits group: `AEHUB_PLAN_CONFIRM_COST` (0.5 USD) and `AEHUB_PLAN_CONFIRM_MINUTES` (10 minutes). 0 turns one off; an invalid value counts as off.
4. **Past a threshold, the `plan_steps` call asks for approval**, with the mechanism that already exists (ADR-037):

   ```mermaid
   flowchart LR
       P[plan_steps, first plan] --> E[Estimate]
       E --> T{Over AEHUB_PLAN_CONFIRM_COST<br/>or _MINUTES?}
       T -- no --> W[Plan written, run goes on]
       T -- yes --> A["waiting_approval, with the estimate<br/>Voice: 'The plan has N steps: about X USD<br/>and about M minutes. Shall I go on? Yes or no.'"]
       A -- yes --> W
       A -- no --> C["cancelled: 'The plan was not confirmed:<br/>its estimate is over the limits set in Settings.'"]
   ```

   The pending approval carries the estimate (`PendingApproval.estimate`), and the Control Plane shows it with "This task is over the thresholds chosen in SETTINGS."
5. **Only the first plan** gets an estimate: rewriting the plan halfway does not ask again. Sub-runs make none: the delegating run's estimate counts.

## Consequences
- The Nucleo (RunsPanel), the run's page and the approval card show "Estimate: about 0.80 USD · about 12 min" beside the plan.
- **Tests:** `tests/agent_engine/test_plan_estimate.py` (the formula, the thresholds, the voice question; end to end: under the threshold, with the estimate in the plan, the event and the run page; over it with a yes, the approval and the question carry the estimate and the run ends; over it with a no, the run closes and says why); `frontend/tests/estimate.test.ts`, `runs.test.tsx` and `components.test.tsx` (the estimate line, in RunsPanel and on the approval card).
- The estimate is wrong when the first calls do not look like the later ones (for example a step with a slow tool). That is why it stays "about", and does not replace the run's limits.
