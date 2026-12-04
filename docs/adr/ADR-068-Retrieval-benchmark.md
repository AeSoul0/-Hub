# ADR-068: A benchmark for document search (Z7)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z7: "A retrieval benchmark: documents and questions with known answers. Recall in the top 5 and citation accuracy enter the gate").

## Context
- Document search (M13) was tested only by single cases of the agent suite: no measure said how often it finds the answer.
- A change to the chunking, the scoring or the embedder could make search worse without CI noticing.

## Decision
1. **The benchmark** lives in `evals/retrieval/`:
   - `corpus/`: eight home and work documents, in Italian and English, plus a diary that talks about the same subjects with different facts, to mislead the search;
   - `questions.json`: 39 questions. Each names the file with the answer and a sentence of the answer (or several, when the file says it in two places). Ten questions use words different from the document's.
2. **The measure** (`backend/app/evaluation/retrieval.py`) indexes the corpus with the real `DocumentIndex` (same chunking, same hybrid search) on an in-memory database, then searches every question:

   | Metric | Meaning |
   |---|---|
   | `recall_at_5` | The right file is among the first 5 results |
   | `recall_at_1`, `mrr` | How high it comes |
   | `citation_accuracy` | The citation of the first result from that file points to an indexed passage (`missing_citations` finds nothing) and the passage contains the answer. The right file at the wrong place counts as an error |

3. **The gate** (`python evals/run_retrieval.py --baseline evals/retrieval_baseline.json`, the CI step "Retrieval Benchmark Gate") fails when:
   - a measure drops below the baseline;
   - `recall_at_5` or `citation_accuracy` drop below 0.9, whatever the baseline;
   - a question found in the baseline is no longer found.
4. **The first defect found and fixed:** the lexical part of the search compared whole words, so «rimborsano» did not find «rimborso», nor «visita» «visite».
   - It now uses a light stem, `stem`: words of at least 6 letters keep their first 5.
   - In PostgreSQL the same rule becomes a prefix search (`rimbo:*`, `ts_query_text`).
   - Result: recall in the top 5 from 97.4% to 100%, correct citations from 97.4% to 100%.

## Consequences
- **Tests:** `tests/unit/test_retrieval_bench.py` checks that the corpus passes the baseline; that the gate sees a drop, a lost question and a citation at the wrong place; that the questions name files that exist; that the stem is the same in Python and in the PostgreSQL query.
- **Limits of the benchmark:**
  - in CI it runs with the `hash` embedder, like the agent suite. The real model is measured on the PC with `--embedder st`, which downloads the model the first time;
  - it runs on SQLite, that is on the Python ranking. In PostgreSQL the lexical part uses `to_tsquery` with the same prefix rule, tested by the `ts_query_text` test.
- **A new question or document** needs the baseline updated with `--update-baseline` in the same PR.
- With the stem, a short prefix can join different words (for example «specie» and «speciale»). The semantic half of the hybrid search and BM25 ranking limit the damage, and the benchmark measures it.
