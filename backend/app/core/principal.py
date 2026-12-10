"""
@file backend/app/core/principal.py
@description Who acts and with what rights: the Principal, the permissions
of each role, the workspace policy, the budget and the execution context of
a task with the capabilities a subagent was delegated. Plain models, shared
by the identity service and the policy engine; re-exported by
app.core.security, where they were defined before.
"""

from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from app.domain.models.identity import RoleEnum


class Permission(str, Enum):
    EXECUTE_SAFE_TOOL = "tool:execute:safe"
    EXECUTE_SENSITIVE_TOOL = "tool:execute:sensitive"
    READ_MEMORY = "memory:read"
    WRITE_MEMORY = "memory:write"
    INVOKE_SUBAGENT = "agent:invoke"
    NETWORK_ACCESS = "network:access"
    FILESYSTEM_ACCESS = "fs:access"


ROLE_PERMISSIONS: Dict[RoleEnum, List[Permission]] = {
    RoleEnum.SYSTEM: list(Permission),
    RoleEnum.ADMIN: list(Permission),
    RoleEnum.MEMBER: [
        Permission.EXECUTE_SAFE_TOOL,
        Permission.READ_MEMORY,
        Permission.WRITE_MEMORY,
    ],
    RoleEnum.USER: [
        Permission.EXECUTE_SAFE_TOOL,
        Permission.READ_MEMORY,
        Permission.WRITE_MEMORY,
        Permission.INVOKE_SUBAGENT,
    ],
    RoleEnum.GUEST: [
        Permission.READ_MEMORY,
    ],
}


class Principal(BaseModel):
    id: str
    role: RoleEnum
    workspace_id: str
    device_id: str | None = None


class WorkspacePolicy(BaseModel):
    allowed_tools: List[str] = Field(
        default_factory=lambda: ["*"]
    )
    # Tools switched off from the Control Plane (F5): never shown to the
    # model and refused if proposed anyway.
    denied_tools: List[str] = Field(
        default_factory=list
    )
    workspace_id: Optional[str] = None


class BudgetState(BaseModel):
    remaining: float = 100.0


class TaskExecutionContext(BaseModel):
    is_subagent: bool = False
    subagent_capabilities: Optional[
        "SubagentCapabilitySet"
    ] = None
    workspace_id: Optional[str] = None
    # Set once the run has read untrusted content (web, files, MCP).
    untrusted_context: bool = False
    # "voice" when the task was spoken (ADR-021): the microphone also hears
    # a TV or another person, so HIGH-risk actions always wait for a human.
    input_channel: str = "text"
    # The tools the skill index picked for the run from the user's task;
    # None when it picked none (every tool). A call to any other tool is
    # refused: an injection cannot reach a tool the task never called for.
    exposed_tools: Optional[List[str]] = None


class SubagentCapabilitySet(BaseModel):
    allowed_tools: List[str]
    allowed_scopes: List[str]
    max_budget: float
    max_runtime: int
    workspace: str
    permissions: List[str]

    @staticmethod
    def intersect(
        parent: "SubagentCapabilitySet",
        delegated: "SubagentCapabilitySet",
        policy: WorkspacePolicy,
    ) -> "SubagentCapabilitySet":
        """
        Calculate the effective child capability set.

        Capabilities can only become narrower:
        parent ∩ delegated ∩ workspace policy.
        """

        if parent.workspace != delegated.workspace:
            raise ValueError(
                "Parent and delegated workspace must match."
            )

        if (
            policy.workspace_id
            and policy.workspace_id != parent.workspace
        ):
            raise ValueError(
                "Workspace policy does not match capability workspace."
            )

        def intersect_wildcards(
            left: List[str],
            right: List[str],
            policy_values: List[str],
        ) -> List[str]:
            sets = [
                set(left),
                set(right),
                set(policy_values),
            ]

            concrete_sets = [
                s for s in sets if "*" not in s
            ]

            if not concrete_sets:
                return ["*"]

            result = set(concrete_sets[0])

            for current in concrete_sets[1:]:
                result &= current

            return sorted(result)

        allowed_tools = intersect_wildcards(
            parent.allowed_tools,
            delegated.allowed_tools,
            policy.allowed_tools,
        )

        allowed_scopes = sorted(
            set(parent.allowed_scopes)
            & set(delegated.allowed_scopes)
        )

        permissions = sorted(
            set(parent.permissions)
            & set(delegated.permissions)
        )

        return SubagentCapabilitySet(
            allowed_tools=allowed_tools,
            allowed_scopes=allowed_scopes,
            max_budget=min(
                parent.max_budget,
                delegated.max_budget,
            ),
            max_runtime=min(
                parent.max_runtime,
                delegated.max_runtime,
            ),
            workspace=parent.workspace,
            permissions=permissions,
        )


# Resolve the forward reference after both models exist.
TaskExecutionContext.model_rebuild()
