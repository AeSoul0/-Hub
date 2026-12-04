# ADR-052: Stop also halts tools running in a thread (Z4)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z4, entry «A command stopped in the middle of a slow tool stops at once»).

## Context
- Stopping a run (the button in the Nucleo, STOP ALL) cancels its asyncio task. The current step is cancelled at once (`run_interruptible`, the kill switch's ADR).
- For asynchronous tools that is enough:
  - the sandbox kills the process;
  - the browser closes the page and Chromium in its `finally` blocks.
- Synchronous tools, though, run in a thread (`asyncio.to_thread`), and a thread cannot be cancelled from outside. The run showed as stopped, but the work went on in the background:
  - the document search could index files for another 40 seconds;
  - the file search could still walk thousands of folders.
- So a second command could find the index still busy (`_SYNC_LOCK`).

## Decision
1. **A stop signal for threads** (`app/core/stopping.py`).
   - `run_stoppable()` starts the function in a thread with a signal of its own, passed through a `ContextVar`.
   - When the waiter is cancelled, it raises the signal and gives the thread up to `STOP_GRACE_SECONDS` (3 s) to reach its next check, then lets the cancellation through. The 3 s are less than the 5 s of `CANCEL_GRACE_SECONDS`: the run ends after the tool, not before.
2. **Every synchronous tool goes through it.** `_execute_registered_tool` uses `run_stoppable` instead of `asyncio.to_thread`. So do `find_files` and `search_in_files`.
3. **Tools stop between one unit of work and the next, never in the middle** (`check_stop()`):
   - the document index stops between one folder and the next, one file and the next and one chunk and the next of the same file. Each file is saved on its own: the finished ones stay, nothing of the current file stays (the unsaved session is rolled back) and the next search picks it up;
   - the file search stops between one folder and the next, the text search between one file and the next.
4. Outside `run_stoppable` the signal is never raised. The synchronisation asked by the DOCUMENTS page stays as it is.

## Consequences
- After a stop the thread ends within the time of one unit of work, and the audit log marks the tool `CANCELLED`, as before.
- The test `tests/unit/test_stopping.py` checks that:
  - the thread stops;
  - a stopped run stops its tool;
  - the file search reads no folders after the stop.
- A test in `test_documents.py` checks that the index keeps the finished files and nothing of the current one. If the signal is not raised, all four fail (verified).
- Only what is a single call stays without an internal check: a web search (DuckDuckGo, which already has its timeout) or writing a file. Writes and moves are a single operation and are never left halfway. A stopped web search ends by itself and its answer is discarded.
