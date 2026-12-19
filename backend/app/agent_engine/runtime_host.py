"""
@file backend/app/agent_engine/runtime_host.py
@description What the runtime's mixins may use of one another.

AgentRuntime is made of mixins (tools, limits, resume, state, subagents),
and each calls methods the others define. For the type checker every mixin
derives from RuntimeHost, which names those shared members; at run time it
is an empty class and AgentRuntime supplies them all.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable, Dict

if TYPE_CHECKING:
    from typing import Awaitable, Optional

    from app.agent_engine.runtime_loop import _Ended


class RuntimeHost:
    """The members of AgentRuntime the mixins rely on (declared for mypy only)."""

    if TYPE_CHECKING:
        tool_gateway: Any
        delegator: Any
        _fail: Callable[..., None]
        _save: Callable[..., Any]
        _notify: Callable[..., Any]
        _run_limits: Callable[..., Any]
        _capabilities: Callable[..., Any]
        _check_before_tool: Callable[..., Any]
        _stop_run: Callable[..., Dict[str, Any]]
        _execute_proposal: Callable[..., Any]
        _input_channel: Callable[..., Any]
        _delegation_scope: Callable[..., Any]
        _record_observation: Callable[..., Any]
        _record_effects: Callable[..., Any]
        _build_tool_spec: Callable[..., Any]
        _file_target: Callable[..., Any]
        execute_task: Callable[..., Any]
        context_manager: Any
        _recall: Callable[..., Any]
        _check_spend: Callable[..., Any]
        _record_usage: Callable[..., Any]
        _index_episode: Callable[..., Any]
        _retry_context: Callable[..., Any]
        _emit_state: Callable[..., Any]
        _park: Callable[..., Any]
        _run_proposals: Callable[..., Awaitable[Optional[_Ended]]]
        _resume_pending_tool_call: Callable[..., Awaitable[Optional[_Ended]]]


__all__ = ["RuntimeHost"]
