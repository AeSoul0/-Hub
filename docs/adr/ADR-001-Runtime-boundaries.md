# ADR-001: Runtime Boundaries

## Status
**Proposed**

## Context
The repository contains advanced agentic components (in `app/runtime/` and `app/agents/`) that run tasks and tools. But the current architecture is only partly declarative, and the language model (LLM) has too direct or implicit an access to the underlying infrastructure.
To reach maturity 100/100, the non-negotiable rule is: *the model must never directly control the infrastructure boundaries.*

Execution decisions, budget allocation and permission checks must happen outside the LLM, deterministically.

## Problem
If the Agent Runtime does not strictly separate planning from execution, we introduce critical security holes (e.g. Tool Bypass, Privilege Escalation) and break the "Fail Closed" principle. We cannot guarantee a reliable audit if execution and intent are not distinct.

## Options
1. **Keep a monolithic agentic loop**: the LLM picks the tool and the runtime runs it at once.
   - *Pro*: simple to build, low initial latency.
   - *Con*: impossible to enforce policies (RBAC, budget), open to prompt injection that forces critical tools to run, hard to intercept a human approval (HITL).
2. **Strict separation of layers (a deterministic pipeline)**:
   - *Plan*: the Planner produces an execution graph or a tool proposal.
   - *Validate*: the Runtime checks that the proposal is well formed (schema).
   - *Authorize*: the Policy Engine checks the privileges (RBAC, identity, budget).
   - *Approve*: if the tool is high risk, the system goes to `WAITING_APPROVAL`.
   - *Execute*: the Executor runs the confined action.
   - *Audit*: the transaction is recorded.
   - *Evaluate*: the outcome is evaluated.

## Decision
We choose **Option 2**. We will build a structural separation between Planner, Executor and Policy Engine. The model will only emit execution intents (Proposals), which the Tool Gateway intercepts and routes.

## Trade-offs
- **Extra latency**: validation and the policy check add p95 overhead.
- **Architectural complexity**: it needs asynchronous state machines to handle interrupted executions (e.g. waiting for a human approval).

## Consequences
- `app/runtime` must be refactored and split into `planner.py` and `executor.py`, with a new `policy_engine.py` (M2).
- The Tool Gateway (M3) becomes the only choke point for access to tools. No tool can be run by calling its Python function directly inside a skill.
- It requires a domain model for identity (Workspace, User, Role) at once, so that the Policy Engine has a context to work on (M1).
