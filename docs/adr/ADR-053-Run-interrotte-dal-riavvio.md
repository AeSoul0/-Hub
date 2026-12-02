# ADR-053: Le run interrotte da un riavvio lo dicono (Z4)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z4, voce «Dopo un riavvio del backend, una run interrotta riprende, oppure dice chiaramente nella conversazione che si è fermata e perché»).

## Context
- Una run vive nel processo che la esegue. Se il backend si ferma (chiuso, caduto, aggiornato), le run in corso si fermano con lui, ma nel database restavano «running» per sempre.
  - Lo storico delle conversazioni le mostrava senza risposta.
  - La pagina RUN le mostrava come ancora attive.
- Il Nucleo, invece:
  - un comando con la richiesta ancora aperta mostrava «Il comando non è partito: Failed to fetch», che è falso, perché era partito;
  - un comando lungo, che aspettava la sua fine come evento, aspettava per sempre.

## Decision
1. **Non si riprendono da sole.** Una run può essersi fermata a metà di uno strumento con effetti (un file scritto, un messaggio mandato), e rifarla senza l'utente non è sicuro. Si dice chiaramente che si è fermata e perché, e l'utente decide se ripeterla.
2. **All'avvio** (`app/agent_engine/restart.py`, chiamato nel `lifespan`) le run rimaste in uno stato che solo un processo vivo può portare avanti (`queued`, `running`, `retrying`, `waiting_tool`) si chiudono:
   - lo stato diventa `failed`;
   - l'errore è «Interrupted: ÆHub restarted while the run was working.», tradotto nella pagina RUN;
   - il risultato è `{"status": "INTERRUPTED"}`. Nella conversazione diventa «Comando interrotto: ÆHub si è riavviato mentre ci lavorava. Ripetilo se ti serve ancora.» (o la versione inglese).
   - Una run ferma su un'approvazione (`waiting_approval`) non si tocca: il suo stato è intero e l'approvazione la riprende anche dopo il riavvio.
3. **Il primo evento di ogni stream** `GET /api/events` è `stream.open` con l'id di questo avvio del backend (`BOOT_ID`, nuovo a ogni avvio).
4. **Il Nucleo** ricorda l'id dell'ultimo avvio visto (`streamOpened` in `keep.ts`):
   - se una richiesta di comando fallisce in rete (`TypeError` di `fetch`), il comando non fallisce: aspetta, con «La connessione con ÆHub si è interrotta: aspetto che torni»;
   - quando lo stream si riapre con un id diverso, ogni comando in attesa finisce con «ÆHub si è riavviato mentre lavorava a questo comando, che quindi si è fermato. Ripetilo se ti serve ancora.»;
   - se l'id è lo stesso (la rete era caduta, il backend no), i comandi persi in rete finiscono con «La connessione è tornata. Se nel frattempo il comando è finito, la risposta è nella cronologia». I comandi lunghi continuano ad aspettare la loro fine come evento;
   - un errore che il backend risponde (per esempio 503) si mostra come prima.
5. `test_event_renderings.py` legge come eventi pubblicati anche le costanti `*_EVENT_TYPE`, quindi `stream.open` ha la sua resa come gli altri.

## Consequences
- Dopo un riavvio niente resta «in corso» per sempre: né nello storico, né nella pagina RUN, né nel Nucleo.
- Test:
  - `test_conversations.py` controlla la chiusura all'avvio: le run vive si chiudono una volta sola, quelle in attesa di approvazione no, e la conversazione mostra la frase;
  - `frontend/tests/restart.test.tsx` controlla il Nucleo nei tre casi: riavvio, stessa partenza, comando lungo. Controlla anche che un errore del backend si mostri ancora com'è.
- Prova a mutazione: se il Nucleo non reagisce a `stream.open`, o se tratta l'errore di rete come prima, falliscono due test.
- Se il riavvio arriva mentre la pagina del Nucleo non è aperta, la frase va nella memoria della conversazione e compare quando si torna.
