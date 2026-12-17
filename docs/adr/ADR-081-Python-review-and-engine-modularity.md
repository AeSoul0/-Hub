# ADR-081: Python code review and engine modularity

## Status
**Accepted** (2026-12-03). Requested by the user:
- "A Python code review: dead or unused code, optimisations and bugs; cleaning up the 40 modules mypy lets through; then a grade out of 100 with sub-sections out of 10";
- the log "`agent_engine` modularity refactoring", verified against the code before starting.

## Context
- **mypy** checked every module, but 40 modules were excluded for 147 known errors: mostly SQLAlchemy columns declared the old way (`Column(...)` on `declarative_base()`), which mypy cannot read; then the runtime's mixins, which use methods defined in one another.
- **Checking the modularity log.** The lines it cited were exact: `timings.py:320`, `model_input.py:26`, `context.py:230` and `:441`, `routing.py:43`; `runtime.py` had 1,679 lines; the `core` imported `agent_engine` 18 times, 14 of them inside `settings_service`'s functions.

  One correction: looking only at the imports at the top of the files, there was no cycle. The cycles existed only counting the imports inside functions, which were there precisely to hide them. Counting them, there were 3 groups: 15 engine modules; `core/interface`, `voice/engines` and `voice/wake`; `home/devices` and `home/store`. The voice cycle came not from wake-word logic inside `core/interface`, as the log said, but from the ElevenLabs voice languages.

## Decision
1. **mypy on everything, with no exceptions.** The list of 40 modules is gone; 0 errors on 180 files:
   - models use `Mapped[...] = mapped_column(...)` and `DeclarativeBase` (SQLAlchemy 2.0). **The schema is identical:** the PostgreSQL DDL of tables, columns, constraints, indexes and defaults, compared before and after, does not change by one line;
   - the runtime's mixins derive from `RuntimeHost`, which declares (for mypy only) what they use from one another;
   - `_check_execution_arguments` returns the Principal, and the `Optional` types are the real ones;
   - a typed accessor for the event bus's Redis client.
2. **The layers:**

   ```mermaid
   flowchart TB
       API[app/api] --> ENG[app/agent_engine, app/agents, app/runtime, app/skills]
       ENG --> CORE[app/core]
       ENG --> LLM[app/llm_config]
       ENG --> CON[app/contracts]
       CORE --> LLM
       CORE --> CON
       CORE -. "on_engine_rebuild callbacks,<br/>registered by the engine" .-> ENG
   ```

   - `app/contracts/` holds the engine's models and errors, shared by the core and the engine;
   - `app/llm_config/` holds providers, prices, roles and routing chains (and, since ADR-087, the context windows);
   - `guardrails` moves into `app/core`;
   - **the core no longer imports the engine.** What the core must call after a settings change (resetting the engine, the Aurora graph, the circuit breakers), the engine registers with `on_engine_rebuild`.
3. **Zero import cycles, counting those inside functions too:** `classes.py` (`SIMPLE_ROLES`, `READ_ONLY_TOOLS` and `command_guess`, out of `timings` and `runtime`); `render.py` (`render_block`); `plan_view.py` (the plan's view, without importing the skill); `load_devices` moves into `home`'s store; `voice/languages.py` (the ElevenLabs voice languages).
4. **`runtime.py` from 1,679 to 993 lines:** the run loop stays in the file; the Critic's verdict goes to `runtime_critic.py`; starting a run to `runtime_start.py`; the loop's shared pieces to `runtime_loop.py`. The log's target was "about 700". The 300 extra lines are the loop itself (`_run_attempt`, `_run_proposals`): splitting it would mean rewriting it, which the log itself advised against. The owner later decided to leave `runtime.py` as it is while it works well.
5. **`tests/unit/test_layering.py`** fails CI when the core imports the engine, even inside a function; when `contracts` or `llm_config` import a layer above them; when an import cycle appears in `app/`. It uses Tarjan's algorithm and counts lazy imports too. Verified by adding a forbidden import on purpose: the test fails.
6. **A bug fixed:** the commands endpoint accepted an image, read it all into memory with no limit, then threw it away, passing only the text to the engine. The Nucleo sends no images. The API now answers 422 with the reason.
7. **Dead code:** vulture, at 60% confidence, finds no unused function or class. Its warnings are FastAPI routes and Pydantic fields (used by the framework), the methods of an SQLAlchemy `TypeDecorator`, and `setup_telemetry`, used in `main.py`, outside `app/`.

## The grade: 85/100

| Area | Grade | Why |
|---|---|---|
| Correctness | 8 | One real bug (the lost image) plus a few type edge cases (an empty `config_value` in the limits, the sandbox's `returncode`). The evaluation gate passes with no regression |
| Types | 9 | mypy clean on every module, with no exceptions. Not 10 because `check_untyped_defs` is off and `ignore_missing_imports` on (later fixed by ADR-084, strict mode) |
| Dead code | 9 | Nothing unused beyond the frameworks' hooks |
| Architecture | 8 | Zero cycles, layers checked by a test. `runtime.py` stays at 993 lines |
| Complexity | 7 | Mean grade A (3.6), but 17 functions are grade D–F. The worst: the evals' `run_case` (72), `PolicyEngine.authorize_tool` (40), `ToolGateway.execute` (37), `check_configuration` (34), `ContextManager.build` (31) |
| Tests | 9 | 1,162 tests, 91% coverage, no warnings, Windows included |
| Static security | 9 | bandit clean (medium and high severity). Guardrails and policy in one place |
| Performance | 9 | The timing gate passes with 8× margins on Linux. Container memory limits are the next step |
| Style | 9 | ruff clean, `@file`/`@description` headers everywhere, consistent names |
| Code documentation | 8 | Every module says what it does and why. The longest functions would want named sub-functions |

## Consequences
- **A new type error anywhere** fails CI. There is no longer a list of modules to hide it in.
- **An import going up from the core to the engine,** or a new cycle, fails `test_layering.py`.
- **Where tests patch:** tests and the evaluation engine patch `skill_registry` in `runtime_start` and `runtime_tools`, and `EventDispatcher` and `AgentStateManager` in their own modules.
- **Next, for complexity:** split `run_case`, `authorize_tool` and `ToolGateway.execute` into named steps, as was done for `runtime.py`.

## Addendum (2026-12-10): the modules of about 1,000 lines, split

Requested by the owner after the 1.0 review: split the modules of about 1,000 lines before adding features. No behaviour changes, and every old import still works, because each module re-exports what it moved.

| Module | Before | After | Where the rest went |
|---|---|---|---|
| `app/agents/orchestrator.py` | 1,030 | 266 (the two endpoints) | `app/agents/command/`: `channels.py` (channels, deliveries, ids, slash commands), `prompt.py`, `speech.py`, `shortcuts.py` (approvals in a word, instant commands, parked and stopped runs), `live.py` (a live command that outlives its request), `respond.py` (`generate_ai_response`) |
| `app/agent_engine/runtime.py` | 993 | 404 (`execute_task`, `_execute_task`) | `runtime_turns.py` (`_run_attempt`), `runtime_proposals.py` (`_run_proposals`), `runtime_start.py` (`_resume_run`). Moved whole, not rewritten |
| `app/memory/store.py` | 914 | 663 (`MemoryStore`) | `retrieval.py`: kinds, hits, chunking, BM25, RRF, stemming |
| `app/evaluation/engine.py` | 892 | 500 (running the cases) | `environment.py` (`eval_environment`), `report.py` (metrics and release gate) |
| `app/api/runs.py` | 846 | 273 (the endpoints) | `run_views.py` (live, history, detail, timeline), `run_stats.py` (spend dashboard) |
| `app/core/security.py` | 860 | 86 (re-exports only) | `request_origin.py` (origins, hosts, cross-origin writes); then `principal.py` (Principal, roles, workspace policy, budget, task context), `identity_service.py` (sessions, the session cookie, the request's Principal) and `policy_engine.py` (the authorization of tool calls) |

- **A limit for the backend.** `scripts/check_file_sizes.py` now also fails CI when a backend module passes 800 lines. `BACKEND_LARGER` lists the modules still longer, which may shrink but not grow. `app/skills/mcp_bridge.py` left the list once split into `mcp_servers.py` and `mcp_connection.py`, and the list is empty. `app/core/security.py` (815) left it earlier, once its models moved to `principal.py`, which let the identity service and the policy engine go to modules of their own.
- **Where tests patch, since the split:** `get_agent_engine` (formerly `get_aurora_app`), `_decision_reply` and `_instant_reply` in `app.agents.command.respond`; `speak` in `app.agents.command.speech`; `_voice` in `app.agents.command.shortcuts`. A patch on the old module no longer reaches the code that moved.
- **The installed app:** `tests/desktop/test_desktop_backend_layout.py` checks that the bundle carries the new modules, that `python -I` from the bundle imports every old name, that no two modules clash on a disk that ignores case, and that every path fits Windows' 260 characters under the per-user install folder.

