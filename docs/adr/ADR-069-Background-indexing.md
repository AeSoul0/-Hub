# ADR-069: Background document indexing, with progress (Z7)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z7, entry «Background indexing with progress visible on DOCUMENTS, large folders included»).

## Context
- On DOCUMENTS, «Sync now» was a request that waited for indexing to end. With a large folder it could take minutes, with no sign of progress.
- The agent's search indexes changed files for at most 40 s. The remaining files waited for the next search, so without new searches the index stayed behind.
- One synchronisation at a time (`_SYNC_LOCK`): an agent search during a long synchronisation stood waiting for it.
- The limit was 2000 files per folder.

## Decision
1. **One indexing job per workspace**, in a backend thread (`app/documents/background.py`):
   - `start` starts it, or returns the one already running;
   - `status` gives the state (`idle`, `running`, `done`, `failed`, `cancelled`), the files examined out of the total, the file being read and, at the end, the synchronisation's report;
   - `cancel` stops it after the current file. Each file is already saved on its own; the remaining ones show as pending and the next synchronisation takes them.
2. **`DocumentIndex.sync`** accepts:
   - `progress(done, total, path)`, called before each file;
   - `cancel`, an event;
   - `wait=False`: if another synchronisation is running it does not wait for it, and the report says `busy`.
3. **The agent's search never waits for a background job:**
   - it searches what is already indexed and says so in the answer («files not indexed yet were not searched»);
   - when its short synchronisation leaves files pending, it starts a background job for those.
4. **API:**
   - `GET /api/documents/index`: the state and progress;
   - `POST /api/documents/index`: start;
   - `DELETE /api/documents/index`: stop;
   - all need the file permission, like the other document routes;
   - `POST /api/documents/sync` and the upload no longer wait for a running synchronisation.
5. **On DOCUMENTS:**
   - «Sync now» starts the background job;
   - a bar shows «Indexing: N of M files» and the file being read;
   - «Stop indexing» interrupts it;
   - you can leave the page: reopening it, the running job shows again;
   - at the end the page says what changed, or that indexing was stopped or failed.
6. **Large folders:** the limit goes from 2000 to 10000 files. For each file the listing only does a `stat` (under a second); the real indexing goes to the background.

## Consequences
- **Tests:**
  - `tests/agent_engine/test_document_background.py`:
    - file-by-file progress and interruption;
    - `busy` with `wait=False`;
    - a single job per workspace, which reaches the end;
    - the stopped job and the failed one;
    - the search that does not wait and hands the rest to a job;
    - the APIs and the permission;
  - `frontend/tests/documentIndexing.test.tsx`: the bar follows the backend, the job stops, the error shows;
  - `memory.test.tsx`: the page with the new button.
- **The job lives in the backend process:** a restart interrupts it. The files already indexed stay, and the next synchronisation picks up the rest, from the page or from an agent search.
- **[PC] To be tried with a real folder of thousands of files:** times and memory with the real embedding model.
