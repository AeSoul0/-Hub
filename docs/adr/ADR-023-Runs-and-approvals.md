# ADR-023: Runs and approvals from the Nucleo and the Control Plane (F2)

## Status
**Accepted** (2026-10-25, the second milestone of the frontend roadmap, F2)

## Context
With F1 the Nucleo showed the engine at work, but stopping a run meant opening the Control Plane. There, the runs were a table of the 50 most recent runs, with no filters and no way to see how close a run was to its limits. The backend could already stop one run (`POST /api/runs/{id}/cancel`) or all of them (`/stop-all`, `/resume`, M4). Three things were missing:

| Missing | Why it mattered |
|---|---|
| **Live totals** | The per-run limits (cost, active time, failed tools, modified files) were checked in the runtime, but the live events carried only the cost of one model call. A tool's outcome was not an event at all |
| **History** | There was no filterable list of runs |
| **Timeline** | The flight recorder stored every event of a run, but no API read it |

## Decision

```mermaid
flowchart LR
    R[Runtime] -- "model.called + details.usage" --> B[(Event bus)]
    R -- "tool.completed + totals" --> B
    B --> N[Nucleo: RUNS tab]
    B --> C[Control Plane: Runs]
    FR[(Flight recorder)] -- "GET /api/runs/{id}/events" --> C
    DB[(Runs table)] -- "GET /api/runs" --> C
    L[Live runs] -- "GET /api/runs/live" --> N
```

1. **Live events carry the run's totals.**
   - `model.called` adds `details.usage`: the run's cost, tokens, calls, tools, failed tools, modified files and active seconds so far.
   - A new event, `tool.completed`, carries the tool's name, `details.succeeded` and the same totals. It is sent after the runtime has counted the outcome, also when that outcome trips the failed-tools limit.
2. **`GET /api/runs/live`** adds the per-run limits and, for each live run, its task (a preview), its parent run and its totals. The totals are read by reference from the running run, so they are current also between two saves.
3. **`GET /api/runs`** is the workspace's history, newest first.

   | Parameter | Meaning |
   |---|---|
   | `status` | One or more states, comma-separated; an unknown state answers 422 |
   | `q` | Text in the task or the run id |
   | `days` | How far back |
   | `subagents` | Include subagent runs or not |
   | `limit`, `offset` | Paging |

4. **`GET /api/runs/{id}/events`** is a run's timeline from the flight recorder: its own events plus the start and end of its subagents, at most the last 500. A damaged line of the file is skipped; a run of another workspace does not exist (404).
5. **Nucleo.**
   - **RUNS tab:** the right pane has two tabs, EVENTS and RUNS. RUNS shows the session's runs with their totals against the limits (amber at 80%, red at the limit), a button to stop each, and its timeline: time from the start and cumulative cost.
   - **Stop everything:** in the top bar, **STOP ALL** asks for a second click within 4 s; it then becomes **ENGINE STOPPED · RESUME**.
   - **Pane switch:** it is called ENGINE, because the pane now holds the runs too.
6. **The Control Plane in the Nucleo's style.**
   - Done in F2: the navigation bar; the Runs page (running, budget, history with filters, spend); the Run view (overview with its limits, timeline); Approvals. They share one CSS module.
   - Left for later: Memory (F5), Security, Settings and Setup (F4).

## Consequences
- The new APIs and events are read-only and touch no tool: `tests/security/test_api_surface.py` lists them among the management routes.
- The active time in the counters runs in the browser between two events, and is realigned at every event or read of `/api/runs/live`. Time spent waiting for an approval does not count, as in the runtime.
- CI tries the real path in the browser smoke test: the Control Plane opens on APPROVALS, and the completed run shows as "completed" in the history.
