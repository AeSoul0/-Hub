# ADR-042: More useful memory (N3)

## Status
**Accepted** (2026-11-27; Roadmap 2, item N3, asked by the user)

## Context
- **Documents:** the search with cited sources looked only at the working folder, not at the folders chosen for the agents (F11).
- **Language:** the embedding model (all-MiniLM-L6-v2) is trained on English, so in Italian it finds memories by meaning less well.
- **Independent commands:** each command was a run of its own. A follow-up question («and tomorrow?») found the previous turn only if the words matched, and the episodes of a long conversation piled up one by one.
- **Constraints:**
  - no external services;
  - little RAM (7.7 GB on the PC);
  - models downloaded only if pinned to a commit with the SHA-256 of each file (ADR-039).

## Decision
1. **The agents' folders in the document index** (`app/documents/index.py`):
   - **What goes in:** the index covers the working folder and the folders of `AEHUB_AGENT_FOLDERS`.
   - **Names in citations:**
     - a file of the working folder is named as before, with its path inside the folder;
     - a file of an agents' folder is named with its full path, so the citation says where it is.
   - **No duplicates:**
     - an agents' folder inside the working one is not indexed twice;
     - a file reachable from two folders goes in only once.
   - **Limits and rules:** the same as before (2000 files, hidden files excluded, symbolic links that leave the folder excluded).
   - **Without a working folder:** the agents' folders are indexed anyway.
   - **DOCUMENTS page:** lists them, each with its state.
2. **A pinned multilingual model:** `paraphrase-multilingual-MiniLM-L12-v2`.
   - **Version:** Xenova's int8 ONNX export at commit `2c4055b1…`, with the SHA-256 of `onnx/model_quantized.onnx` and `tokenizer.json`.
   - **Size:** about 120 MB instead of the about 470 MB of the fp32 version.
   - **Compatibility:** the same 384 dimensions and the same pooling (mean), so no database change.
   - **MEMORY page:** suggests it and explains it. After the change, «Recompute the vectors» redoes the embeddings of memories and documents.
   - **Default value:** stays all-MiniLM-L6-v2, because changing it alone would leave the stored vectors with nothing to compare against until they are recomputed.
   - **Check in CI:** `scripts/check_embedding_pin.py` checks the commit and the fingerprints in CI. If they do not match it prints the ones to write, so a new model is pinned without downloading it by hand.
3. **The conversation** (`app/memory/store.py`):
   - **Recent turns:** each run gets at level L5 the last 3 turns of the same session, before the memories found by similarity.
   - **Summary:**
     - when a session goes over 30 runs, the 15 oldest become a single memory «Summary of 15 earlier exchanges», with one shortened «- question -> answer» line per run;
     - their episodes are deleted;
     - the summary is built from the text, without calling the model: no cost or wait, and it is repeatable.
   - **Untrusted memories:** if even one run of the group had external content, the summary is untrusted and the Context Manager puts it among the data.

## Consequences
- **«And tomorrow?» after «what is the weather in Milan?»:** the first turn is in the context even with no words in common.
- **Long conversations:** memory does not grow by one episode per command forever, and retrieval finds fewer duplicates.
- **Lost details:** summarised old answers lose the details beyond 200 characters.
- **Tests:**
  - `tests/agent_engine/test_documents.py`: agents' folders, duplicates, removal, no working folder;
  - `tests/agent_engine/test_context_rag.py`: recent turns in the same session and not in another, summary, trust;
  - `frontend/tests/memory.test.tsx`: the folders on DOCUMENTS.
- **Not verified here:**
  - the multilingual model's quality on Italian, because huggingface.co cannot be reached from this session (the fingerprints come from CI);
  - the real folders of the user's PC.

## Alternatives considered
- **A summary written by the model:** more readable, but on CPU it costs minutes and with a paid model it costs money at every threshold. Rejected for now.
- **The fp32 multilingual model:** slightly more precise, but four times heavier in RAM. Rejected.
- **The multilingual model as the default:** better for Italian, but it silently breaks the search by meaning for whoever already has memories. Postponed: it is chosen on MEMORY.
