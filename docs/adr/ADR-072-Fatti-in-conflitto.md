# ADR-072: Fatti in conflitto nella memoria (Z7)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z7, voce «Fatti in conflitto: quello nuovo sostituisce il vecchio, e nel dubbio Aurora chiede»).

## Context
- La memoria a lungo termine salvava ogni fatto, preferenza o regola come una voce nuova. Se il dentista cambiava, restavano «Il dentista è il dott. Rossi» e «Il dentista è la dott.ssa Bianchi», e il richiamo poteva riportare quello vecchio.
- Capire se due frasi si contraddicono richiede un giudizio. Il backend può vedere che due memorie parlano della stessa cosa; decidere quale vale lo fa il modello, e nel dubbio l'utente.
- Una memoria scritta da un contenuto non fidato (dopo aver letto una pagina web o un documento) non deve poter cancellare quello che l'utente ha detto.

## Decision
1. **Memorie simili** (`MemoryStore.similar`):
   - si confrontano solo memorie dello stesso tipo (fatto, preferenza o regola);
   - sono simili quando la maggior parte dei termini della più corta, ridotti alla radice come nella ricerca (ADR-068), compare in entrambe: almeno 2 termini e il 60%;
   - per le memorie di uno o due termini basta la metà, così «Answer in Italian» e «Answer in English» risultano simili;
   - lo stesso testo ripetuto non è un conflitto: si salva una volta sola, come prima.
2. **Gli strumenti di salvataggio** (`save_semantic_memory`, `save_procedural_memory`, `save_user_preference`) hanno il parametro `replaces`:
   - **Ci sono memorie simili e `replaces` manca:** non si salva niente. Il modello riceve le memorie simili, con il testo e l'id, e tre strade: indicare quella superata, tenerle entrambe con `replaces="none"`, oppure **chiedere all'utente** se non sa quale vale.
   - **`replaces` nomina una delle memorie simili** (con il testo, anche con maiuscole o spazi diversi, oppure con l'id): **quella nuova sostituisce la vecchia**, che viene cancellata. La risposta dice quale memoria è stata sostituita, e la traccia della run lo conserva.
   - **`replaces` non corrisponde a nessuna memoria simile:** non si salva niente, e il modello lo sa.
   - **Contenuto non fidato:** una run segnata come non fidata non può sostituire una memoria fidata. Riceve «ask the user which is right» e la memoria dell'utente resta.
3. **Selezione degli strumenti:** il caso di valutazione ha trovato che «update it» non proponeva `save_semantic_memory`. Sono stati aggiunti esempi in italiano e in inglese per gli aggiornamenti: «aggiorna», «ora è», «è cambiato», «non è più», «update it», «is now», «changed», «no longer».

## Consequences
- **Test:** `tests/agent_engine/test_memory_conflicts.py` controlla:
  - il fatto nuovo che sostituisce il vecchio;
  - due fatti tenuti entrambi, e la sostituzione indicata con l'id;
  - le preferenze brevi in conflitto;
  - le memorie non collegate e quelle ripetute, che non sono conflitti;
  - un `replaces` sbagliato, che non salva nulla;
  - il contenuto non fidato, che non sostituisce.
- **Valutazione:** il nuovo caso `memory-conflict-replaced` nella suite degli agenti, con la baseline aggiornata. I costi degli altri casi cambiano di poco, perché lo schema degli strumenti ha un parametro in più.
- **Limiti:**
  - la somiglianza è lessicale: due frasi in conflitto scritte con parole diverse («il medico dei denti») non vengono viste. Il modello resta libero di usare `replaces` con il testo di una memoria che gli è stata mostrata simile, e il richiamo le riporta entrambe;
  - due fatti simili ma veri tutti e due (due gatti, due auto) chiedono un passaggio in più, `replaces="none"`.
- **In MEMORIA** l'utente vede le memorie aggiornate. La memoria sostituita non resta nella lista, ma la traccia della run dice cosa ha sostituito.
