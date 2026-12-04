# ADR-053: Runs interrupted by a restart say so (Z4)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z4: "After a backend restart, an interrupted run resumes, or says clearly in the conversation that it stopped and why").

## Context
- A run lives in the process that runs it. If the backend stops (closed, crashed, updated), the running runs stop with it, but in the database they stayed "running" forever: the conversation history showed them with no answer, and the RUNS page showed them as still active.
- The Nucleo, meanwhile:
  - showed "The command did not start: Failed to fetch" for a command whose request was still open, which is false, since it had started;
  - waited forever for the end event of a long command.

## Decision
1. **Runs do not resume on their own.** A run may have stopped halfway through a tool with effects (a file written, a message sent), and redoing it without the user is not safe. It says clearly that it stopped and why, and the user decides whether to repeat it.
2. **At start-up** (`app/agent_engine/restart.py`, called in the `lifespan`), the runs left in a state only a live process can move forward (`queued`, `running`, `retrying`, `waiting_tool`) are closed:

   | Field | Value |
   |---|---|
   | State | `failed` |
   | Error | "Interrupted: ÆHub restarted while the run was working.", translated on the RUNS page |
   | Result | `{"status": "INTERRUPTED"}`; in the conversation: "Command interrupted: ÆHub restarted while working on it. Repeat it if you still need it." |

   A run stopped at an approval (`waiting_approval`) is not touched: its state is whole, and the approval resumes it even after the restart.
3. **The first event of every stream** `GET /api/events` is `stream.open`, with the id of this backend start (`BOOT_ID`, new at every start).
4. **The Nucleo** remembers the id of the last start it saw (`streamOpened` in `keep.ts`):

```mermaid
flowchart TD
    F[A command's request fails on the network<br/>fetch TypeError] --> W["The command waits:<br/>'The connection with ÆHub dropped: waiting for it to come back'"]
    W --> O{stream.open: same BOOT_ID?}
    O -- "different: ÆHub restarted" --> X["Every waiting command ends:<br/>'ÆHub restarted while working on this command,<br/>which therefore stopped. Repeat it if you still need it.'"]
    O -- "same: only the network dropped" --> Y["Commands lost on the network end:<br/>'The connection is back. If the command finished meanwhile,<br/>the answer is in the history.'<br/>Long commands keep waiting for their end event"]
```

   An error the backend does answer (for example 503) shows as before.
5. `test_event_renderings.py` also reads the `*_EVENT_TYPE` constants as published events, so `stream.open` has its rendering like the others.

## Consequences
- After a restart nothing stays "running" forever: not in the history, not on the RUNS page, not in the Nucleo.
- **Tests:** `test_conversations.py` checks the close at start-up (live runs close once, runs waiting for an approval do not, and the conversation shows the sentence); `frontend/tests/restart.test.tsx` checks the Nucleo in the three cases (restart, same start, long command) and that a backend error still shows as it is.
- **Mutation check:** if the Nucleo does not react to `stream.open`, or treats the network error as before, two tests fail.
- If the restart comes while the Nucleo page is not open, the sentence goes to the conversation's memory and shows when the user comes back.
