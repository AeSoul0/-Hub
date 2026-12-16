# ADR-103: Messages written while Aurora works (queue and steer)

## Status
**Accepted** (2026-12-15). Roadmap point 5: a message written while the model works can wait in a queue or reach the answer being written; the default is chosen in SETTINGS; the queue can be edited, removed, reordered and sent all at once, attachments included; after a stop or a restart the queue is paused, not lost.

## Context
- Until now every message started its own command at once (the "moons" around the sphere). A correction ("shorter, please") started a second answer instead of changing the first; a follow-up started before the answer it follows had ended.
- The model input is rebuilt from the run's context on every turn (`model_input.build_input`, ADR-032), for every provider: a note added to that context is read at the next turn with no provider-specific work.
- T3 Code (MIT) chooses between queue and steer per message (`packages/client-runtime/src/state/composerDispatch.ts`, `resolveComposerDispatchMode`): a default mode, an alternate modifier that flips it, and queue whenever steering cannot take the message. ÆHub reuses that logic (`frontend/src/lib/nucleo/queue.ts`, `dispatchMode`, MIT notice in the header); none of T3 Code's look or names.

## Decision
- **The setting.** `AEHUB_BUSY_MESSAGES` (SETTINGS → Messages written while Aurora works): `queue` (default), `steer`, `parallel` (the former behaviour). It reaches the Nucleo through `GET /api/interface` (`busy_messages`). Alt+Enter sends with the other of queue and steer.
- **The queue lives in the browser** (IndexedDB `aehub-nucleo`, store `queue`; memory when IndexedDB is missing): the texts and the attachments as they would be sent. Nothing changes in the database or in the stored data format. A message goes when no answer is being written, one at a time. Send all at once joins the texts with a blank line and the attachments without duplicates. One message can go now as a note (steer), unless it has files.
- **Paused, never lost.** The queue pauses on a stop (`reply.stopped`), on a failed answer, when ÆHub restarted under a live command, and when the page opens on a queue left from before (reload, crash, a new window). Resume sends it on.
- **Steer.** `POST /api/orchestrator/steer {command_id, note_id, text}` adds a note to the inbox of a live command of the same principal (`app/agent_engine/reply/steering.py`): `accepted`, `not_running` (the command ended, or ÆHub restarted: the Nucleo queues the message) or `full` (10 notes). A note has the same input guardrail as a command and at most 4,000 characters. The run takes the notes at the start of each turn into its worker context; `build_input` shows them last, after the task and the tool results, saying the latest wins. A turn that ends with an answer while an unread note arrived writes the answer again with the note, if the run has a turn left. Notes still unread when the command ends go back to the Nucleo (`answer.steer_unread`) and go first in the queue. Only the command's own run reads its inbox, never a subagent.
- The route is a management route: it runs no tool. What the run does after reading the note goes through the Tool Gateway like everything else.

## Consequences
- A correction reaches the answer it corrects; follow-ups wait their turn and can be edited before they go.
- The inbox is in memory: after a restart there is nothing to steer, and the message stays in the queue (paused).
- A queue is per browser: another window does not see it.
- **Tests**: `tests/agent_engine/test_steering.py`; `frontend/tests/messageQueue.test.tsx`; `tests/desktop/test_desktop_message_queue.py` (real engine and PostgreSQL, Chromium with IndexedDB, Italian at 360 px and English at 1280 px: a note reaches the running command and the answer follows it, refused once it ended; the queue survives a reload paused and goes on Resume; steer from the page; the setting on SETTINGS).
