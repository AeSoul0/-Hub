# ADR-027: Memory and documents from the Control Plane (F6)

## Status
**Accepted** (2026-10-28, sixth milestone of the frontend roadmap, F6)

## Context
Long-term memory (M6) and the document index (M13) work in the engine, but the interface controlled little of them:

- **Memories:** the MEMORY page was in the old style, in English. It showed the memories, could only add preferences and forgot them one at a time. It could not search, edit a memory, or mark one as trusted.
- **Parameters only from the environment, with a restart:**
  - memory on or off (`AEHUB_MEMORY_ENABLED`);
  - minimum similarity;
  - embedder and model;
  - maximum document size.
- **Documents:** had no page. The `[doc: file#lines]` citations in answers stayed plain text, with no way to see the cited passage.

## Decision
1. **Five new settings without a restart**, with the M12 mechanism (validated and written to the audit as `settings.update`):
   - `AEHUB_MEMORY_ENABLED`: `on`/`off`; the old `0`/`1` environment values still work;
   - `AEHUB_MEMORY_MIN_SIMILARITY`: from 0 to 1;
   - `AEHUB_EMBEDDER`: `sentence-transformers` or `hash`;
   - `AEHUB_EMBEDDING_MODEL`: a model name, no paths;
   - `AEHUB_DOCUMENTS_MAX_FILE_MB`: from 0.1 to 200.

   They are read on every use. A change of embedder rebuilds it on the next call.
2. **Vectors after a change of embedder.** The store counts the memories whose vectors come from another embedder: they are still found by words, but no longer by meaning. `POST /api/memory/reembed` recomputes them all with the current embedder, together with the document chunks of the same workspace.
3. **Memory API**, always within the user's scope (workspace and principal):
   - **List:** by kind, by trust, or with a search that uses the engine's own hybrid retrieval. Counts and status come with the list.
   - **Write:** the user writes facts, preferences and rules; episodes come only from runs.
   - **Edit:** text and kind. New text gets a new vector and is marked `user-edit`; a duplicate is refused.
   - **"I trust it":** makes trusted a memory written after external content, so a preference or a rule enters every run. It goes through the same protections as a preference (input guardrail, no secrets) and is written to the audit as `memory.trust` before it happens.
   - **Forget the untrusted ones:** `DELETE /api/memory?scope=untrusted`. The parameter is required, so a wrong call does not delete everything.
4. **Documents API:**
   - **Upload** (`POST /api/documents/upload`):
     - only for an admin with file access;
     - accepts only a plain, visible file name, with a supported extension, within the maximum size;
     - the file lands at the top of the working folder, never outside it, not even through a symlink;
     - a file with the same name is replaced only when asked.

     Name, size and SHA-256 are checked before the audit is written (`document.upload`), then the file is written and indexed at once.
   - **Search and passages:** `GET /api/documents/search` and `GET /api/documents/passage` show the user the index's results and the text a citation points to. What they return goes only to the screen, never to a model: the agent still searches with its `search_documents` tool.
5. **Interface, in the Nucleo's style:**
   - **MEMORY:**
     - how it remembers: switch, similarity, embedder and model, recomputing the vectors;
     - adding a memory;
     - search and filters;
     - list with in-place editing, "I trust it" and "Forget" with a confirmation;
     - "Forget the untrusted ones".
   - **DOCUMENTS** (new):
     - folder and totals;
     - synchronisation;
     - maximum size;
     - upload;
     - search with the passages;
     - table of the files, with the error of those that cannot be read.
   - **Citations in answers:** in the Nucleo and in a run's outcome, every `[doc: file#lines]` becomes a chip that opens the cited passage. If the citation is not in the index, it says so.

## Consequences
- `tests/security/test_api_surface.py` lists the new routes. None starts work or runs a tool.
- Recomputing the vectors with a local model downloads it on first use (~90 MB for the default) and can take a few seconds for thousands of memories.
- The working folder stays a start-up parameter (launcher or `AEHUB_ALLOWED_DIRS`), shown read-only.
- Interface coverage (`docs/coverage/frontend-coverage.md`) goes from 74% to 80%.
