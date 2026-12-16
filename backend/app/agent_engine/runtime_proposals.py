"""
@file backend/app/agent_engine/runtime_proposals.py
@description The tool calls of one worker turn (part of AgentRuntime, Q1):
in order, each checked against the run's limits before and after, run
through the Tool Gateway and saved; a call that needs an approval parks the
run with the rest of the turn.
"""

from __future__ import annotations

from typing import Any, List, Optional

from app.agent_engine.control import (
    RunLimits,
    run_interruptible,
)
from app.agent_engine.runtime_host import RuntimeHost
from app.agent_engine.runtime_loop import _Ended, _RunLoop
from app.contracts.errors import (
    ApprovalRequiredError,
    RunInterrupted,
)
from app.contracts.models import (
    AgentRunStatus,
    ToolProposal,
)
from app.core.security import (
    Principal,
    SubagentCapabilitySet,
)


class ProposalsMixin(RuntimeHost):
    """The tool calls of a worker turn, through the Tool Gateway."""

    async def _run_proposals(
        self,
        loop: _RunLoop,
        *,
        cancellation_token: Optional[Any],
        capability_set: Optional[SubagentCapabilitySet],
        limits: RunLimits,
        principal: Principal,
        proposals: List[ToolProposal],
        run_id: str,
        session_id: str,
        workspace_id: str,
    ) -> Optional[_Ended]:
        """
        The tool calls of one worker turn, in order: limits checked before and
        after each, each run through the Tool Gateway, the run saved after
        each. A call that needs an approval parks the run with the rest of
        the turn. Returns _Ended when the run ends here.
        """
        for index, proposal in enumerate(proposals):
            if not isinstance(
                proposal,
                ToolProposal,
            ):
                raise TypeError("Worker returned an invalid ToolProposal instance.")

            if proposal.run_id != run_id:
                loop.agent_run.status = AgentRunStatus.FAILED

                self._save(
                    loop.agent_run,
                    loop.current_attempt,
                    loop.turn,
                    loop.worker_context,
                    loop.last_feedback,
                )

                raise PermissionError(
                    "Tool proposal run_id does not match the active execution run."
                )

            limit_stop = self._check_before_tool(
                loop.agent_run,
                proposal,
                limits,
            )

            if limit_stop is not None:
                return _Ended(
                    self._stop_run(
                        loop.agent_run,
                        limit_stop,
                        loop.current_attempt,
                        loop.turn,
                        loop.worker_context,
                        loop.last_feedback,
                    )
                )

            await self._emit_state(
                session_id,
                run_id,
                "tool_running",
                workspace_id=workspace_id,
                tool=proposal.tool_name,
            )
            loop.worker_context.setdefault("tools_used", []).append(proposal.tool_name)

            try:
                self._record_observation(
                    loop.worker_context,
                    await run_interruptible(
                        self._execute_proposal(
                            proposal=proposal,
                            principal=principal,
                            session_id=session_id,
                            workspace_id=workspace_id,
                            run_id=run_id,
                            untrusted_context=bool(loop.worker_context.get("untrusted_context")),
                            capabilities=capability_set,
                            input_channel=self._input_channel(loop.worker_context),
                            exposed_tools=loop.worker_context.get("exposed_tools"),
                            delegation=self._delegation_scope(
                                loop.agent_run,
                                principal,
                                limits,
                                capability_set,
                                plan=loop.worker_context.setdefault("plan", {}),
                            ),
                        ),
                        cancellation_token,
                    ),
                )

            except RunInterrupted as exc:
                return _Ended(
                    self._stop_run(
                        loop.agent_run,
                        exc,
                        loop.current_attempt,
                        loop.turn,
                        loop.worker_context,
                        loop.last_feedback,
                    )
                )

            except ApprovalRequiredError as exc:
                # The other calls of the same turn wait in the
                # durable state and run after the decision.
                return _Ended(
                    await self._park(
                        loop.agent_run,
                        loop.worker_context,
                        proposal,
                        exc.approval_id,
                        proposals[index + 1 :],
                        loop.current_attempt,
                        loop.turn,
                        loop.last_feedback,
                    )
                )

            limit_stop = self._record_effects(
                loop.agent_run,
                loop.worker_context["observations"][-1],
                limits,
            )

            if limit_stop is not None:
                return _Ended(
                    self._stop_run(
                        loop.agent_run,
                        limit_stop,
                        loop.current_attempt,
                        loop.turn,
                        loop.worker_context,
                        loop.last_feedback,
                    )
                )

            self._save(
                loop.agent_run,
                loop.current_attempt,
                loop.turn,
                loop.worker_context,
                loop.last_feedback,
            )

        return None


__all__ = ["ProposalsMixin"]
