# ADR-048: Waits that match the request's complexity (Z1)

## Status
**Accepted** (2026-11-30; Roadmap 3, item Z1). It covers the answer that no longer cancels the run, the timing of each phase (Z1-A) and the class the Nucleo shows when the command arrives (Z1-B).

## Context
- The Nucleo sends a command with `POST /api/orchestrator/ask` (or `/listen` for voice), with `delivery=live`, and gets the rest over SSE.
- The orchestrator wrapped the run in `asyncio.wait_for(..., AEHUB_ANSWER_TIMEOUT_SECONDS)`, 45 seconds. When it expired, the run was **cancelled**, even though the run's own time limit is `AEHUB_RUN_TIMEOUT_SECONDS`, 900 seconds.
- So an agentic task (a plan of several steps, ADR-047) lasting more than 45 seconds failed halfway. A simple question and a long task had the same maximum wait, though they should differ. ADR-029 had already flagged it as a limit to revisit.

## Decision

### Waiting for the answer no longer stops the run

```mermaid
sequenceDiagram
    participant N as Nucleo
    participant O as Orchestrator
    participant R as Run
    N->>O: POST /ask (delivery=live, command_id)
    O->>R: start
    O-->>N: answer.class (simple / long, usual time)
    alt finished within AEHUB_ANSWER_TIMEOUT_SECONDS (45 s)
        R-->>O: answer
        O-->>N: HTTP reply
    else still running
        O-->>N: {"working": true}
        Note over N: "It is taking longer: ÆHub goes on working..."
        R-->>O: answer, later
        O-->>N: answer.final (or answer.failed) over SSE
    end
```

1. A live command still running after `AEHUB_ANSWER_TIMEOUT_SECONDS` makes the request answer `{"working": true}` (`orchestrator.STILL_WORKING`). The run goes on to its own limit; when it ends, the answer arrives as an `answer.final` (or `answer.failed`) event with the command's `command_id`.
2. **A request that goes away** (the page closed, a proxy cut it) also leaves the run going, and its end arrives as an event.
3. **A command that is not live** (WebSocket, calls without `delivery=live`) has no such wait: nobody follows its events, so the request lasts as long as the run, within the run's limit. Before, it was cancelled after 45 seconds.
4. **In the Nucleo** a `working` answer is handled like a request cut by a proxy (502/504): a system line says "It is taking longer: ÆHub goes on working and the answer will arrive here."; the drafts, the plan and the run's events keep showing; for a voice command, what was heard shows at once and is not repeated at the end.

### The time of each phase (Z1-A)
5. **Every Nucleo command has a stopwatch** (`app/agent_engine/timings.py`, `CommandTiming` in a `ContextVar`). The orchestrator opens it and closes it when the command ends, even after its request. The points every command passes add their time:
   - **the model adapter:** each request's time, under "model", or "critic" inside `timing_phase("critic")`, opened around the Critic's check;
   - **the Tool Gateway:** each tool's time, under "tools";
   - **the run's events and the draft:** the first visible sign (a tool in use, an approval, the plan, a subagent) and the first word of the answer.
6. **A command's class comes from what it did:**

   | Class | When |
   |---|---|
   | `instant` | An instant command, with no model |
   | `simple` | No tool |
   | `tools` | A tool other than the plan's |
   | `agentic` | A plan (`plan.updated`) |

   The answer to an approval given in one word stays out of the medians, because it resumes work already started.
7. **Each class has a promise** (`TARGETS`, proposed by Roadmap 3, to be confirmed by the user):

   | Class | First visible sign | Whole command |
   |---|---|---|
   | `instant` | within 0.3 s | within 0.3 s |
   | `simple` | within 1.5 s | within 5 s |
   | `tools` | within 2 s | depends on the task |
   | `agentic` | within 5 s | depends on the task |

8. **Where the times show:**
   - the last 500 commands stay in memory;
   - `GET /api/system/timings` (admin only) gives the median and 95th percentile per class: of the whole command, of the first sign and the first word, and of the model, Critic and tools time;
   - Control Plane → SYSTEM, "Response times", compares them with the promise: "kept", "exceeded" or "no data";
   - Prometheus has `aehub_command_seconds`, `aehub_command_first_visible_seconds` and `aehub_command_phase_seconds`.
   - Only commands that ended well count. Failed or stopped ones are counted apart.

### What the Nucleo shows at once (Z1-B)
9. **The expected class arrives before any model call.** As soon as a live command goes to the engine (not instant, not answering an approval), the orchestrator publishes `answer.class` with the `command_id`; the guess, `simple` if routing picks triage or the fast worker (`triage_role`, on the text alone), otherwise `long`; and the estimate, the median of the commands already ended with the same guess (`null` the first time). The guess stays in the command's stopwatch, so the estimate learns from what commands then really did.
10. **The Nucleo shows it in place of the draft until the draft arrives:** "Answering" or "Working on it: it may take several steps"; "usually about 1 min 20 s", when there is an estimate; "12 s so far", updated every second. The line goes when the draft or the answer arrives.

### The time ÆHub adds, checked in CI (Z1-C)
11. **`tests/agent_engine/test_overhead.py`** runs the real engine (loop, Tool Gateway, guardrails, Critic, Context Manager, memory) in the eval environment. The model is the suite's scripted one, taking 0.2 s per request as a provider would. ÆHub's time is the whole command minus model and tools: under 0.4 s per model request, for a simple answer and for one with a tool; locally 40–90 ms per command. A fast command sent while a slow one runs ends in its own time, and the slow one goes on.
12. **`test_an_instant_command_keeps_its_promise`** (`test_instant_commands.py`): an instant command, with Tool Gateway and audit, has a median under the promised 0.3 s.
13. **Both run on Linux and Windows** (`build-and-test`, `backend-windows`).

## Consequences
- Long tasks reach the end. Their maximum length is the run's (`AEHUB_RUN_TIMEOUT_SECONDS`, in SETTINGS), and STOP ALL stops them as before.
- `AEHUB_ANSWER_TIMEOUT_SECONDS` now says only how long the request waits before leaving the answer to the event. It stays at 45 seconds.
- A run followed in the background stays tied to the backend's process: a restart interrupts it as before. Resuming after a restart is Z4.
- **Times are lost at every backend restart:** they are in memory. Enough for the estimate and the trend; Prometheus keeps them if used.
- **The stopwatch does not slow commands:** sums in memory and a few Prometheus counters.
- **The guess is only a hint:** it comes from the text, like routing. A command guessed "simple" that then uses tools ends in the "tools" class, and its length enters the "simple" estimate, which so reflects what really happens.
