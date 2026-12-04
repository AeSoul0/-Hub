# ADR-069: Indicizzazione dei documenti in background, con l'avanzamento (Z7)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z7, voce «Indicizzazione in background con avanzamento visibile in DOCUMENTS, anche per cartelle grandi»).

## Context
- In DOCUMENTS, «Sincronizza ora» era una richiesta che aspettava la fine dell'indicizzazione. Con una cartella grande poteva durare minuti, senza nessuna indicazione di avanzamento.
- La ricerca dell'agente indicizza i file cambiati per al massimo 40 s. I file rimasti aspettavano la ricerca successiva, quindi senza ricerche nuove l'indice restava indietro.
- Una sola sincronizzazione alla volta (`_SYNC_LOCK`): una ricerca dell'agente durante una sincronizzazione lunga restava ferma ad aspettarla.
- Il limite era di 2000 file per cartella.

## Decision
1. **Un lavoro di indicizzazione per spazio di lavoro**, in un thread del backend (`app/documents/background.py`):
   - `start` lo avvia, oppure restituisce quello già in corso;
   - `status` dice lo stato (`idle`, `running`, `done`, `failed`, `cancelled`), i file esaminati sul totale, il file in lettura e, alla fine, il resoconto della sincronizzazione;
   - `cancel` lo ferma dopo il file in corso. Ogni file è già salvato da solo; quelli rimasti risultano in attesa e li prende la sincronizzazione successiva.
2. **`DocumentIndex.sync`** accetta:
   - `progress(done, total, path)`, chiamato prima di ogni file;
   - `cancel`, un evento;
   - `wait=False`: se un'altra sincronizzazione è in corso non la aspetta, e il resoconto dice `busy`.
3. **La ricerca dell'agente non aspetta mai un lavoro in background:**
   - cerca in quello che è già indicizzato e lo dice nella risposta («files not indexed yet were not searched»);
   - quando la sua sincronizzazione breve lascia file in attesa, avvia un lavoro in background per quelli.
4. **API:**
   - `GET /api/documents/index`: lo stato e l'avanzamento;
   - `POST /api/documents/index`: avvia;
   - `DELETE /api/documents/index`: ferma;
   - tutte richiedono il permesso sui file, come le altre rotte dei documenti;
   - `POST /api/documents/sync` e il caricamento non aspettano più una sincronizzazione in corso.
5. **In DOCUMENTS:**
   - «Sincronizza ora» avvia il lavoro in background;
   - una barra mostra «Indicizzazione: N di M file» e il file in lettura;
   - «Ferma l'indicizzazione» la interrompe;
   - si può lasciare la pagina: riaprendola, il lavoro in corso compare di nuovo;
   - alla fine la pagina dice cosa è cambiato, oppure che l'indicizzazione è stata fermata o non è riuscita.
6. **Cartelle grandi:** il limite passa da 2000 a 10000 file. Per ogni file l'elenco fa solo un `stat` (sotto il secondo); l'indicizzazione vera va in background.

## Consequences
- **Test:**
  - `tests/agent_engine/test_document_background.py`:
    - l'avanzamento file per file e l'interruzione;
    - `busy` con `wait=False`;
    - un solo lavoro per spazio di lavoro, che arriva alla fine;
    - il lavoro fermato e quello fallito;
    - la ricerca che non aspetta e passa il resto a un lavoro;
    - le API e il permesso;
  - `frontend/tests/documentIndexing.test.tsx`: la barra segue il backend, il lavoro si ferma, l'errore si vede;
  - `memory.test.tsx`: la pagina con il nuovo pulsante.
- **Il lavoro vive nel processo del backend:** un riavvio lo interrompe. I file già indicizzati restano, e il resto lo riprende la sincronizzazione successiva, dalla pagina o da una ricerca dell'agente.
- **[PC] Da provare con una cartella vera di migliaia di file:** tempi e memoria con il modello di embedding vero.
