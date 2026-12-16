"""
@file tests/support/gateway_test_data.py
@description Tool contracts and invocations shared by gateway tests.
"""

from app.contracts.models import ToolSpec
from app.core.security import Principal
from app.runtime.tool_gateway import ToolInvocation


def make_spec(
    *,
    risk_level: str = "LOW",
    max_cost: float = 0.0,
    idempotent: bool = False,
    requires_approval: bool = False,
) -> ToolSpec:
    """
    Build a complete ToolSpec using the canonical runtime contract.
    """
    return ToolSpec(
        name="test_tool",
        version="1.0.0",
        description="Test tool",
        input_schema={},
        output_schema={},
        risk_level=risk_level,
        permissions=[],
        network_access=False,
        filesystem_access=False,
        max_runtime=10,
        max_output=4000,
        max_cost=max_cost,
        idempotent=idempotent,
        requires_approval=requires_approval,
        sandbox_profile="default",
        audit_policy="standard",
    )


def make_invocation(
    principal_id: str,
    workspace_id: str,
    *,
    spec: ToolSpec | None = None,
    arguments: dict | None = None,
) -> ToolInvocation:
    """
    Build an isolated ToolInvocation with complete security context.
    """
    principal = Principal(
        id=principal_id,
        role="user",
        workspace_id=workspace_id,
    )

    return ToolInvocation(
        tool_name="test_tool",
        arguments=arguments or {"value": "hello"},
        principal=principal,
        session_id="session-test",
        spec=spec or make_spec(),
        tool_call_id="call-test",
        run_id="run-test",
    )
