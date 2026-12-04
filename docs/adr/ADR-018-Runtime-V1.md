# ADR-018: V1 runtime — Docker Compose, PostgreSQL and a native agent engine

## Status
**Accepted** (2026-10-18)

## Context
The project specification (Rev. 2.1, §5.3 and §6.7) describes for V1 a Tauri v2 desktop client with a Python sidecar (`aehub-core`) based on **LangGraph**, persistence on **SQLite** (`SqliteSaver`, `aehub.db`) and semantic memory on embedded **LanceDB/Chroma**.

The code took another road:
- the agent engine is **native** (`app/agent_engine/`: `AgentEngine` → `AgentRuntime` → Worker → `ToolGateway` → `AgentChecker`), with its state persisted in `AgentRun` and approvals and idempotency in the database;
- persistence is **PostgreSQL with pgvector**, with queues and events on **Redis**;
- deployment is **Docker Compose** (`docker-compose.yaml`) and the frontend is **Next.js**, served as a web app and not inside Tauri;
- CI (`.github/workflows/ci.yml`) runs the tests against the `pgvector/pgvector:pg15` and `redis:7-alpine` services.

The agent loop does not yet run tools end to end (see `ROADMAP.md`, M1). Leaving the choice of stack open blocks the next milestones: each of them (HITL, guardrails, budget, RAG) depends on where state, checkpoints and indexes live.

## Problem
Specification and code diverge on three points: the orchestration framework (LangGraph or native), storage (SQLite/LanceDB or Postgres/pgvector) and packaging (Tauri sidecar or Compose). Without an explicit decision, every session risks "moving closer to the specification" by rewriting parts that work.

## Options
1. **Align with the specification at once** (LangGraph + SQLite + Tauri).
   - *Pro*: consistent with the document; a single "zero-setup" installer.
   - *Con*: rewriting the runtime, the state and the existing tests before the loop even works; LangGraph does not provide by itself the Tool Gateway, HITL bound to the arguments, or the budget, which would have to be written anyway.
2. **Keep the current stack for V1** (native engine + Postgres/pgvector + Redis + Compose) and postpone the desktop packaging.
   - *Pro*: no rewrite; Postgres already offers BM25 (`tsvector`) and vectors (`pgvector`) for the hybrid RAG of §4.3; the same stack serves as the Control Plane in V2 (§6.1).
   - *Con*: a heavier local install (Docker and Compose are needed); the "setup in about 10 minutes" goal depends on a `make demo` script, not an installer.
3. **Hybrid at once**: native engine, but SQLite storage for V1 and Postgres only for V2.
   - *Pro*: a lighter local start.
   - *Con*: two persistence backends to maintain and test, with no equivalent of vectors and BM25 in SQLite.

## Decision
We adopt **option 2**. For V1, up to the First Milestone (§6.8):
- orchestration stays the **native engine** `app/agent_engine`; LangGraph is not reintroduced;
- persistence stays **PostgreSQL + pgvector**, with Redis for queues and events;
- the reference environment is **Docker Compose**, both locally and in CI;
- the **Tauri v2** desktop client is built after the First Milestone, as a shell over a frontend and backend that already work. At that point a dedicated ADR will decide whether the local sidecar uses an embedded Postgres or a SQLite adapter.

## Trade-offs
- **Pro**: milestones M1–M7 work on a single architecture already covered by tests; no work is thrown away.
- **Con**: until Tauri arrives, V1 is not "zero-setup"; the loopback security of §5.3 means for now a bind on `127.0.0.1`, an `Origin` check on the WebSocket and hashed session tokens (M3).

## Consequences
- The specification must be updated to **Rev. 2.2**: §5.3 and §6.7 describe the desktop architecture as a post-milestone goal, and §4.3 names pgvector/tsvector as the V1 RAG engine.
- The milestones of `ROADMAP.md` assume this stack; a change of stack needs a new ADR that replaces this one.
- The name "LangGraph" in the Cockpit UI (§5.1) is to be read as "the agents' execution graph".
