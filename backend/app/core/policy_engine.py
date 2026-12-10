"""
@file backend/app/core/policy_engine.py
@description The authorization boundary of tool calls: the tools switched
off from the Control Plane, the workspace policy as configured now, and the
policy engine that allows, denies or asks approval for a proposal.
Re-exported by app.core.security, where it was defined before.
"""

from typing import FrozenSet, Optional

from app.contracts.models import (
    PolicyDecision,
    PolicyDecisionEnum,
    ToolProposal,
    ToolSpec,
)
from app.core.principal import (
    ROLE_PERMISSIONS,
    BudgetState,
    Permission,
    Principal,
    TaskExecutionContext,
    WorkspacePolicy,
)
from app.core.runtime_config import config_value


def disabled_tools() -> FrozenSet[str]:
    """
    Tool names in AEHUB_DISABLED_TOOLS (Control Plane, then environment).
    """
    configured = config_value("AEHUB_DISABLED_TOOLS", "") or ""

    return frozenset(
        name.strip()
        for name in configured.split(",")
        if name.strip()
    )


def workspace_policy(workspace_id: Optional[str] = None) -> WorkspacePolicy:
    """
    The policy of the workspace as configured now.
    """
    return WorkspacePolicy(
        denied_tools=sorted(disabled_tools()),
        workspace_id=workspace_id,
    )


class PolicyEngine:
    """
    Central authorization boundary.

    No LLM output is trusted directly. Authorization is derived from:
    - principal RBAC;
    - workspace policy;
    - delegated subagent capabilities;
    - network/filesystem permissions;
    - budget;
    - tool/proposal consistency.
    """

    @staticmethod
    def authorize_tool(
        principal: Optional[Principal],
        tool_spec: ToolSpec,
        tool_proposal: ToolProposal,
        workspace_policy: WorkspacePolicy,
        budget_state: BudgetState,
        task_context: TaskExecutionContext,
    ) -> PolicyDecision:

        if principal is None:
            return PolicyDecision(
                decision=PolicyDecisionEnum.DENY,
                reason="Missing principal.",
            )

        if (
            tool_spec.name
            != tool_proposal.tool_name
        ):
            return PolicyDecision(
                decision=PolicyDecisionEnum.DENY,
                reason=(
                    "Tool proposal does not match ToolSpec."
                ),
            )

        if (
            workspace_policy.workspace_id
            and principal.workspace_id
            != workspace_policy.workspace_id
        ):
            return PolicyDecision(
                decision=PolicyDecisionEnum.DENY,
                reason=(
                    "Principal workspace does not match "
                    "policy workspace."
                ),
            )

        if (
            task_context.workspace_id
            and principal.workspace_id
            != task_context.workspace_id
        ):
            return PolicyDecision(
                decision=PolicyDecisionEnum.DENY,
                reason=(
                    "Principal workspace does not match "
                    "execution workspace."
                ),
            )

        if (
            tool_spec.max_cost > 0
            and budget_state.remaining
            < tool_spec.max_cost
        ):
            return PolicyDecision(
                decision=PolicyDecisionEnum.DENY,
                reason="Insufficient execution budget.",
            )

        if (
            task_context.exposed_tools is not None
            and tool_spec.name not in task_context.exposed_tools
        ):
            return PolicyDecision(
                decision=PolicyDecisionEnum.DENY,
                reason=(
                    f"Tool {tool_spec.name} is not among the tools "
                    "picked for this task."
                ),
            )

        if tool_spec.name in workspace_policy.denied_tools:
            return PolicyDecision(
                decision=PolicyDecisionEnum.DENY,
                reason=(
                    f"Tool {tool_spec.name} is disabled "
                    "in the Control Plane."
                ),
            )

        allowed_tools = set(
            workspace_policy.allowed_tools
        )

        if (
            "*"
            not in allowed_tools
            and tool_spec.name not in allowed_tools
        ):
            return PolicyDecision(
                decision=PolicyDecisionEnum.DENY,
                reason=(
                    f"Tool {tool_spec.name} denied "
                    "by WorkspacePolicy."
                ),
            )

        required_permission = (
            Permission.EXECUTE_SENSITIVE_TOOL
            if tool_spec.risk_level.upper()
            == "HIGH"
            else Permission.EXECUTE_SAFE_TOOL
        )

        if task_context.is_subagent:
            capabilities = (
                task_context.subagent_capabilities
            )

            if capabilities is None:
                return PolicyDecision(
                    decision=PolicyDecisionEnum.DENY,
                    reason=(
                        "Subagent lacks explicit "
                        "capability set."
                    ),
                )

            if (
                capabilities.workspace
                != principal.workspace_id
            ):
                return PolicyDecision(
                    decision=PolicyDecisionEnum.DENY,
                    reason=(
                        "Subagent capability "
                        "workspace mismatch."
                    ),
                )

            if (
                "*"
                not in capabilities.allowed_tools
                and tool_spec.name
                not in capabilities.allowed_tools
            ):
                return PolicyDecision(
                    decision=PolicyDecisionEnum.DENY,
                    reason=(
                        f"Tool {tool_spec.name} "
                        "is not delegated."
                    ),
                )

            if (
                required_permission.value
                not in capabilities.permissions
            ):
                return PolicyDecision(
                    decision=PolicyDecisionEnum.DENY,
                    reason=(
                        "Subagent lacks permission "
                        f"'{required_permission.value}'."
                    ),
                )

            for permission in tool_spec.permissions:
                if permission not in capabilities.permissions:
                    return PolicyDecision(
                        decision=PolicyDecisionEnum.DENY,
                        reason=(
                            "Subagent lacks tool "
                            f"permission '{permission}'."
                        ),
                    )

            if (
                tool_spec.network_access
                and Permission.NETWORK_ACCESS.value
                not in capabilities.permissions
            ):
                return PolicyDecision(
                    decision=PolicyDecisionEnum.DENY,
                    reason=(
                        "Subagent lacks NETWORK_ACCESS "
                        "permission."
                    ),
                )

            if (
                tool_spec.filesystem_access
                and Permission.FILESYSTEM_ACCESS.value
                not in capabilities.permissions
            ):
                return PolicyDecision(
                    decision=PolicyDecisionEnum.DENY,
                    reason=(
                        "Subagent lacks "
                        "FILESYSTEM_ACCESS permission."
                    ),
                )

        else:
            role_permissions = set(
                ROLE_PERMISSIONS.get(
                    principal.role,
                    [],
                )
            )

            if (
                required_permission
                not in role_permissions
            ):
                return PolicyDecision(
                    decision=PolicyDecisionEnum.DENY,
                    reason=(
                        f"Principal role "
                        f"'{principal.role.value}' "
                        "lacks permission "
                        f"'{required_permission.value}'."
                    ),
                )

            for permission in tool_spec.permissions:
                try:
                    required = Permission(permission)
                except ValueError:
                    return PolicyDecision(
                        decision=PolicyDecisionEnum.DENY,
                        reason=(
                            f"Unknown tool permission "
                            f"'{permission}'."
                        ),
                    )

                if (
                    required
                    not in role_permissions
                ):
                    return PolicyDecision(
                        decision=PolicyDecisionEnum.DENY,
                        reason=(
                            "Principal lacks required "
                            "tool permission "
                            f"'{permission}'."
                        ),
                    )

            if (
                tool_spec.network_access
                and Permission.NETWORK_ACCESS
                not in role_permissions
            ):
                return PolicyDecision(
                    decision=PolicyDecisionEnum.DENY,
                    reason=(
                        "Principal lacks "
                        "NETWORK_ACCESS permission."
                    ),
                )

            if (
                tool_spec.filesystem_access
                and Permission.FILESYSTEM_ACCESS
                not in role_permissions
            ):
                return PolicyDecision(
                    decision=PolicyDecisionEnum.DENY,
                    reason=(
                        "Principal lacks "
                        "FILESYSTEM_ACCESS permission."
                    ),
                )

        if tool_spec.requires_approval:
            return PolicyDecision(
                decision=PolicyDecisionEnum.REQUIRE_APPROVAL,
                reason="Tool requires explicit approval.",
            )

        # An injected instruction can only act through the model's next
        # proposal, so after untrusted content a HIGH action always needs a
        # human, whatever the tool's own approval flag says.
        if (
            task_context.untrusted_context
            and tool_spec.risk_level.upper() == "HIGH"
        ):
            return PolicyDecision(
                decision=PolicyDecisionEnum.REQUIRE_APPROVAL,
                reason=(
                    "HIGH-risk action proposed after untrusted "
                    "content requires explicit approval."
                ),
            )

        if (
            task_context.input_channel == "voice"
            and tool_spec.risk_level.upper() == "HIGH"
        ):
            return PolicyDecision(
                decision=PolicyDecisionEnum.REQUIRE_APPROVAL,
                reason=(
                    "HIGH-risk action asked by voice requires "
                    "approval on screen."
                ),
            )

        return PolicyDecision(
            decision=PolicyDecisionEnum.ALLOW,
            reason=(
                "Permission granted by role and policies."
            ),
        )
