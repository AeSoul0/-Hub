# ADR-048: Attese coerenti con la complessità della richiesta (Z1)

## Status
**Accepted** (2026-11-30; Roadmap 3, punto Z1). Questo ADR copre la prima parte di Z1; le classi di richiesta, i loro tempi promessi e la misura dei tempi per fase lo estenderanno.

## Context
- Il Nucleo manda un comando con `POST /api/orchestrator/ask` (o `/listen` per la voce), con `delivery=live`, e riceve il resto via SSE.
- L'orchestratore avvolgeva la run in `asyncio.wait_for(..., AEHUB_ANSWER_TIMEOUT_SECONDS)`, 45 secondi. Allo scadere la run veniva **annullata**, anche se il suo limite di tempo è `AEHUB_RUN_TIMEOUT_SECONDS`, cioè 900 secondi.
- Quindi un compito agentico (un piano di più passi, ADR-047) che durava più di 45 secondi falliva a metà. Una domanda semplice e un compito lungo avevano la stessa attesa massima, mentre dovrebbero averne diverse. ADR-029 lo segnalava già come limite da rivedere.

## Decision
1. **L'attesa della richiesta non ferma più la run.**
   - Un comando live che dopo `AEHUB_ANSWER_TIMEOUT_SECONDS` è ancora in corso fa rispondere alla richiesta `{"working": true}` (`orchestrator.STILL_WORKING`).
   - La run continua fino al suo limite.
   - Quando finisce, la risposta arriva come evento `answer.final` (o `answer.failed`) con il `command_id` del comando.
2. **Anche una richiesta che se ne va** (la pagina chiusa, un proxy che la taglia) lascia la run in corso, e la fine arriva come evento.
3. **Un comando non live** (WebSocket, chiamate senza `delivery=live`) non ha questa attesa: nessuno ne segue gli eventi, quindi la richiesta dura quanto la run, entro il limite della run. Prima veniva annullato dopo 45 secondi.
4. **Nel Nucleo** una risposta `working` è trattata come una richiesta tagliata da un proxy (502/504):
   - una riga di sistema dice «Ci vuole più tempo: ÆHub continua a lavorare e la risposta arriverà qui.»;
   - le bozze, il piano e gli eventi della run continuano a comparire;
   - per un comando vocale, ciò che è stato sentito compare subito e non viene ripetuto alla fine.

## Consequences
- I compiti lunghi arrivano in fondo. La loro durata massima è quella della run (`AEHUB_RUN_TIMEOUT_SECONDS`), che si cambia in IMPOSTAZIONI, e FERMA TUTTO li ferma come prima.
- `AEHUB_ANSWER_TIMEOUT_SECONDS` ora dice solo per quanto la richiesta aspetta prima di lasciare la risposta all'evento. Il valore resta 45 secondi.
- Una run seguita in background resta legata al processo del backend: un riavvio la interrompe come prima. La ripresa dopo un riavvio è Z4.
