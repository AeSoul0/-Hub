# ADR-068: Banco di prova della ricerca nei documenti (Z7)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z7, voce «Banco di prova della ricerca: documenti e domande con risposte note. Nel gate entrano il richiamo nei primi 5 risultati e la correttezza delle citazioni»).

## Context
- La ricerca nei documenti (ADR della M13) era provata solo da casi singoli della suite degli agenti: nessuna misura diceva quanto spesso trova la risposta.
- Una modifica alla divisione in pezzi, al punteggio o all'embedder poteva peggiorare la ricerca senza che la CI se ne accorgesse.

## Decision
1. **Il banco di prova** sta in `evals/retrieval/`:
   - `corpus/`: otto documenti di casa e di lavoro, in italiano e in inglese, più un diario che parla degli stessi argomenti con fatti diversi, per confondere la ricerca;
   - `questions.json`: 39 domande. Ognuna nomina il file con la risposta e una frase della risposta (o più frasi, quando il file la dice in due punti). Dieci domande usano parole diverse da quelle del documento.
2. **La misura** (`backend/app/evaluation/retrieval.py`) indicizza il corpus con il `DocumentIndex` vero (stessa divisione in pezzi, stessa ricerca ibrida) su un database in memoria, poi cerca ogni domanda:
   - `recall_at_5`: il file giusto è tra i primi 5 risultati;
   - `recall_at_1` e `mrr`: quanto in alto arriva;
   - `citation_accuracy`: la citazione del primo risultato da quel file punta a un passaggio indicizzato (`missing_citations` non trova nulla) e quel passaggio contiene la risposta. Il file giusto con il punto sbagliato conta come errore.
3. **Il gate** (`python evals/run_retrieval.py --baseline evals/retrieval_baseline.json`, passo «Retrieval Benchmark Gate» della CI) fallisce se:
   - una misura scende sotto la baseline;
   - `recall_at_5` o `citation_accuracy` scendono sotto 0,9, qualunque sia la baseline;
   - una domanda trovata nella baseline non viene più trovata.
4. **Primo difetto trovato e corretto:** la parte lessicale della ricerca confrontava le parole intere, quindi «rimborsano» non trovava «rimborso» e «visita» non trovava «visite».
   - Ora usa una radice leggera, `stem`: le parole di almeno 6 lettere tengono le prime 5.
   - In PostgreSQL la stessa regola diventa una ricerca per prefisso (`rimbo:*`, `ts_query_text`).
   - Risultato: richiamo nei primi 5 dal 97,4% al 100%, citazioni giuste dal 97,4% al 100%.

## Consequences
- **Test:** `tests/unit/test_retrieval_bench.py` controlla:
  - il corpus passa la baseline;
  - il gate vede un calo, una domanda persa e una citazione al punto sbagliato;
  - le domande nominano file che esistono;
  - la radice è la stessa in Python e nella query di PostgreSQL.
- **Limiti del banco di prova:**
  - in CI gira con l'embedder `hash`, come la suite degli agenti. Il modello vero si misura sul PC con `--embedder st`, che scarica il modello la prima volta;
  - gira su SQLite, cioè sul ranking in Python. In PostgreSQL la parte lessicale usa `to_tsquery` con la stessa regola dei prefissi, provata dal test di `ts_query_text`.
- **Una domanda nuova o un documento nuovo** richiedono di aggiornare la baseline con `--update-baseline` nella stessa PR.
- Con la radice, un prefisso corto può unire parole diverse (per esempio «specie» e «speciale»). La parte semantica della ricerca ibrida e l'ordinamento BM25 limitano il danno, e il banco di prova lo misura.
