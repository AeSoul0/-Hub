"""
@file backend/app/core/security.py
@description Identity, RBAC, workspace isolation and policy enforcement:
the public entry point, which re-exports the modules they live in.

- principal.py: the Principal, role permissions, workspace policy, budget,
  task context and subagent capabilities;
- identity_service.py: sessions, the session cookie and the request's
  Principal;
- policy_engine.py: the tools switched off and the policy engine;
- request_origin.py: origins, hosts and cross-origin writes.

Import from here or from the module itself: both hand out the same objects.
"""

# Imported here before the split and used by name from app.core.security
# (tests, the evals): kept, outside __all__ as before.
from app.contracts.models import (  # noqa: F401 - re-exported by their old name
    PolicyDecision,
    PolicyDecisionEnum,
    ToolProposal,
    ToolSpec,
)
from app.domain.models.identity import RoleEnum  # noqa: F401 - re-exported by its old name
from app.core.identity_service import (
    MIN_ACCESS_KEY_LENGTH,
    SESSION_COOKIE,
    IdentityService,
    hash_session_token,
    is_short_access_key,
    resolve_principal,
    resolve_session,
)
from app.core.policy_engine import (
    PolicyEngine,
    disabled_tools,
    workspace_policy,
)
from app.core.principal import (
    ROLE_PERMISSIONS,
    BudgetState,
    Permission,
    Principal,
    SubagentCapabilitySet,
    TaskExecutionContext,
    WorkspacePolicy,
)
from app.core.request_origin import (
    LOOPBACK_HOSTS,
    UNSAFE_METHODS,
    allowed_hosts,
    allowed_origins,
    host_name,
    is_cross_origin_write,
    is_host_allowed,
    is_origin_allowed,
)


__all__ = [
    "BudgetState",
    "IdentityService",
    "LOOPBACK_HOSTS",
    "MIN_ACCESS_KEY_LENGTH",
    "Permission",
    "PolicyEngine",
    "Principal",
    "ROLE_PERMISSIONS",
    "SESSION_COOKIE",
    "SubagentCapabilitySet",
    "TaskExecutionContext",
    "UNSAFE_METHODS",
    "WorkspacePolicy",
    "allowed_hosts",
    "allowed_origins",
    "disabled_tools",
    "hash_session_token",
    "host_name",
    "is_cross_origin_write",
    "is_host_allowed",
    "is_origin_allowed",
    "is_short_access_key",
    "resolve_principal",
    "resolve_session",
    "workspace_policy",
]
