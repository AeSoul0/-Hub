# ADR-072: Conflicting facts in memory (Z7)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z7: "Conflicting facts: the new one replaces the old one, and when in doubt Aurora asks").

## Context
- Long-term memory saved every fact, preference or rule as a new entry. If the dentist changed, "The dentist is Dr Rossi" and "The dentist is Dr Bianchi" both stayed, and recall could bring back the old one.
- Telling whether two sentences contradict each other takes judgement. The backend can see that two memories are about the same thing; deciding which one holds is the model's job, and when in doubt the user's.
- A memory written by untrusted content (after reading a web page or a document) must not be able to delete what the user said.

## Decision
1. **Similar memories** (`MemoryStore.similar`):
   - only memories of the same kind (fact, preference or rule) are compared;
   - they are similar when most terms of the shorter one, reduced to their stem as in search (ADR-068), appear in both: at least 2 terms and 60%;
   - for memories of one or two terms, half is enough, so "Answer in Italian" and "Answer in English" are similar;
   - the same text repeated is not a conflict: it is saved once, as before.
2. **The save tools** (`save_semantic_memory`, `save_procedural_memory`, `save_user_preference`) take a `replaces` parameter:

```mermaid
flowchart TD
    S[Save a memory] --> Q{Similar memories?}
    Q -- no --> W[Saved]
    Q -- yes --> R{replaces given?}
    R -- no --> M["Nothing saved. The model gets the similar memories<br/>and three ways: name the outdated one,<br/>keep both with replaces='none', or ask the user"]
    R -- "'none'" --> W
    R -- "names one of them (text or id)" --> U{Untrusted run and<br/>a trusted memory?}
    U -- yes --> A["Refused: 'ask the user which is right'"]
    U -- no --> X[New one saved, old one deleted;<br/>the run's trace keeps which]
    R -- "matches none" --> N[Nothing saved, and the model knows]
```

   A name matches with the memory's text (also with different capitals or spaces) or its id.
3. **Tool selection.** The eval case found that "update it" did not offer `save_semantic_memory`. Examples were added for updates in Italian and English: «aggiorna», «ora è», «è cambiato», «non è più», "update it", "is now", "changed", "no longer".

## Consequences
- **Tests:** `tests/agent_engine/test_memory_conflicts.py` checks the new fact replacing the old one; two facts both kept, and a replacement named by id; short conflicting preferences; unrelated and repeated memories, which are not conflicts; a wrong `replaces`, which saves nothing; untrusted content, which does not replace.
- **Evaluation:** the new case `memory-conflict-replaced` in the agent suite, with the baseline updated. The other cases' costs change a little, because the tools' schema has one more parameter.
- **Limits:**
  - similarity is lexical: two conflicting sentences in different words ("the teeth doctor") are not seen. The model stays free to use `replaces` with the text of a memory it was shown as similar, and recall brings both back;
  - two similar facts that are both true (two cats, two cars) need one more step, `replaces="none"`.
- **In MEMORY** the user sees the updated memories. The replaced memory is no longer in the list, but the run's trace says what it replaced.
