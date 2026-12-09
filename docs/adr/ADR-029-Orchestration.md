# ADR-029: Orchestration and subagents (F8)

## Status
**Accepted** (2026-11-04, eighth milestone of the frontend roadmap, F8)

## Context
- **Subagents:** `spawn_subagent` existed with its tests (M9). It narrowed tools, permissions and budget to the parent's and passed the taint from untrusted content to the child. But no production path called it: the worker could not delegate.
- **Run tree:** the child did not store its parent, so the run tree could only be rebuilt from the `subagent.*` events.
- **Costs:** a child's cost did not count toward the parent's budget. Three children could spend three times what the parent had left.
- **Critic:** its verdicts went out as `checker.accepted` and `checker.rejected`, with no attempt and no instruction. A final rejection did not go out at all.
- **Role:** it could only be forced for every run (`AEHUB_FORCE_ROLE`), not for one command.

## Decision
1. **A delegation tool, `delegate_task`, as a native skill** (`app/skills/orchestration_skill.py`), not a special path of the runtime.
   - It goes through the Tool Gateway like any other tool: policy, schema, guardrail, audit. A tool switched off in TOOLS stays off.
   - It needs the `agent:invoke` permission: an admin can delegate, a member cannot.
   - Its risk is MEDIUM: delegating spends money, but each action of the child has its own checks and approvals.
   - Only a run that needs it sees it: the skill index picks it from the task's words (delegate, subagent, in parallel, …), like any other tool.
2. **The runtime gives the tool the run's context**, as it already does for memory: a `DelegationScope` (`app/agent_engine/delegation.py`) lasts for a single call. It holds the parent, the Principal, the parent's live totals and the way to start a child, which the AgentEngine puts in the runtime.
3. **Limits of delegation:**
   - **One level only:** a subagent does not see `delegate_task`, and the tool refuses the call anyway if it comes from a subagent.
   - **How many:** at most `AEHUB_RUN_MAX_SUBAGENTS` children per run (a new setting without a restart, default 3). With 0 delegation is off and the tool disappears.
   - **The child's budget:** what it asks for, never more than the parent has left. If it does not ask, half of what is left.
   - **The child's cost adds to the parent** (`usage.cost`, plus `subagents` and `subagent_cost`). The parent stops at its next model call if its budget is spent. The monthly ledger already counted it, because the child records its own calls.
   - A child that failed or was stopped also costs the parent what it spent.
4. **The child's role:** the parent can ask for `architect`, `research`, `fast_worker` or `triage`; otherwise the triage decides. It cannot ask for the Critic. The role stays stored in the task, so a child resumed after an approval goes back to the same worker. The Critic is the same independent one as in every run.
5. **The child's answer is untrusted content for the parent:** it arrives fenced like any untrusted output. After it, the parent's HIGH actions need an approval. The child may have read a page or a document, and its text may carry an injected instruction.
6. **A child waiting for an approval is parked on its own.** The parent gets the `waiting_approval` state and goes on; approving resumes only the child.
   - Alternative rejected: parking the parent too. It would need a chained resume, and the parent would wait without knowing for how long.
   - The answer of a child resumed this way does not go back to the parent: it is read in its own run.
7. **Run tree:** the child stores `parent_run_id`, and `run.started` carries it.
   - A run's view lists its subagents (role, state, cost, task).
   - The history shows each child under its parent.
   - The Nucleo already ordered them so (F2), but until now it read the parent only from `subagent.*`.
8. **The Critic's verdicts on the timeline:**
   - `checker.accepted`, `checker.rejected`, the new `checker.failed` and `retry.requested` carry the attempt and the maximum (`attempt`, `details.max_attempts`);
   - a request to redo carries the correction, a rejection the reason, both cut at 500 characters.
9. **A command's role:** `/api/orchestrator/ask` (field `role`) and the WebSocket (`role` in the message) accept an implementing role.
   - It applies to that command, before `AEHUB_FORCE_ROLE` and the triage.
   - It stays in the task, so a resume uses the same role.
   - An unknown role or the Critic gives 422 (an error on the WebSocket).
   - The Nucleo has the choice next to the command field: "auto" lets the triage decide.

## Consequences
- Interface coverage (`docs/coverage/frontend-coverage.md`) goes from 84% to 87%.
- The child has the maximum time the ResourceManager gives its task.
- The Nucleo waits at most 45 seconds for a command (`/api/orchestrator/ask`), so a long delegation started from there can be cut off. The limit already existed; it is to be reviewed with the System page (F9). **Superseded by ADR-048 (Z1):** after 45 seconds the request leaves the answer to the `answer.final` event and the run goes on until its limit.
- Evals do not use delegation: their tool catalogue does not contain it.
