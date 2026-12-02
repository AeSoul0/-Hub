# ADR-050: Frontend collegato a tutto il backend (Z3)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z3). Prima parte: la WebSocket `/ws/orchestrator` (punto 1). Seconda parte: l'inventario nei due sensi, gli eventi mostrati, le impostazioni con l'errore accanto al campo e i ripieghi nascosti (punti 2, 4, 5 e 6). Terza parte: i tipi generati dallo schema OpenAPI (punto 3). Z3 è completo.

## Context
- Z3 chiede che il frontend usi tutto il backend dove serve, e che il backend non abbia parti che nessuno chiama.
- La WebSocket `/ws/orchestrator` era il terzo modo di dare un comando, dopo `POST /api/orchestrator/ask` (testo) e `/listen` (voce). Era rimasta da F1 per «altri client»: i canali C1 (T3 Code) e C2 (Telegram).
- Nessuno la usava: né il Nucleo, né il Control Plane, né il launcher, né l'app desktop.
- Era indietro rispetto a `/ask`:
  - la risposta arrivava solo alla fine, senza bozza in diretta;
  - un solo comando alla volta;
  - niente classe della richiesta né stima del tempo (ADR-048);
  - niente versione parlata (ADR-049).
- Era comunque una superficie da difendere: Origin, cookie di sessione, audio in base64.

## Decision
1. **La WebSocket si toglie**, insieme a ciò che serviva solo a lei: la decodifica dell'audio in base64 e i suoi test.
2. **I comandi entrano solo da `/ask` e `/listen`.** Il loro avanzamento e le risposte tornano come eventi su `GET /api/events` (SSE), come già fa il Nucleo.
3. **I canali C1 e C2**, quando arriveranno, useranno le stesse due route, oppure un adattatore lato server con il proprio ADR. Non si riapre una terza strada che resta indietro.
4. `tests/security/test_api_surface.py` controlla che nessuna route `/ws/` torni senza revisione.
5. **Inventario nei due sensi** (`tests/security/test_frontend_api_routes.py`): ogni indirizzo che il frontend chiama è una route (R1), e ogni route, con ciascuno dei suoi metodi, ha un chiamante nel frontend oppure una ragione scritta in `NOT_FROM_THE_FRONTEND` (il ritorno da Google, il lancio dell'app desktop, `/health` e la documentazione dell'API). Una route nuova senza interfaccia fa fallire la CI.
6. **Ogni evento ha la sua resa** (`tests/unit/test_event_renderings.py`): il test legge dal backend i tipi di evento pubblicati (bus, dispatcher, `_notify` del motore, `LIVE_EVENT_TYPE`) e dal frontend quelli gestiti. Un evento senza resa fallisce, e così un gestore di un evento che non esiste più. Oggi l'elenco delle eccezioni (`NOT_SHOWN`) è vuoto.
7. **Ogni impostazione si cambia dalla sua pagina, con l'errore accanto al campo** (`tests/unit/test_settings_pages.py`). Il test legge `SPECS` del backend e le pagine del frontend. Un'impostazione va bene se SettingsForm la disegna nella pagina IMPOSTAZIONI (un gruppo intero o un elenco con `pick`), oppure se una pagina la nomina e mostra il suo errore con `FieldError`. In DOCUMENTI, MEMORIA e STRUMENTI l'errore finiva in una nota in cima o in fondo: ora sta accanto al campo, come in VOCE e CASA. Lo stesso vale per la lingua, l'avviso della voce e il motore della voce. `FieldError` è un componente unico in `components/control-plane/FieldError.tsx`.
8. **Niente dati finti.** Se il backend non risponde l'interfaccia lo dice, con il motivo e «Riprova». Il controllo dei blocchi `catch` del frontend ha trovato un solo ripiego nascosto: la pagina VOCE, senza `/api/voice`, nascondeva lo stato e diceva che non c'erano modelli scaricati. Ora mostra l'errore e scrive che i modelli non si conoscono. Restano best-effort, per scelta: il conteggio delle approvazioni (il Nucleo mostra già «offline»), la lettura di `sessionStorage` e le frasi lette ad alta voce, il cui testo resta comunque sullo schermo.
9. **I tipi del frontend vengono dallo schema OpenAPI del backend.**
   - Ogni risposta JSON dichiara il suo corpo con modelli `Shape` (`backend/app/api/shapes.py`, `extra="forbid"`). Un campo mandato e non dichiarato fa fallire la risposta, così lo schema non resta indietro: i test che chiamano la route lo trovano.
   - `scripts/export_openapi.py` scrive lo schema in `frontend/openapi.json`. `npm run api:types` genera da lì `frontend/src/lib/api/gen/schema.ts` (openapi-typescript). Le pagine nominano un corpo come `Schemas["VoiceStatus"]` (`lib/api/types.ts`), mai a mano.
   - In CI: se lo schema o i tipi generati differiscono da quelli nel repository, il passo «API Schema and Generated Types» fallisce. Se il frontend usa un campo che il backend non manda più, fallisce il controllo dei tipi.
   - `tests/security/test_api_types.py`: ogni route JSON dichiara il suo corpo. Fanno eccezione solo le route che rispondono altro (uno stream, un file, una pagina), elencate in `NOT_JSON` con quello che rispondono. Nel frontend nessuna chiamata ha il corpo scritto in linea (`getJson<{ ... }>`), e nessun tipo scritto a mano prende il nome di un corpo dello schema.
   - `fastapi` e `pydantic` hanno versione fissa, perché lo schema dipende da loro: aggiornarle vuol dire rigenerare lo schema.
   - Prima parte: voce, interfaccia, app desktop, Google, conversazioni, audit e `/health`. Generare i tipi ha già trovato le fixture dei test che non corrispondevano al backend (campi mancanti in VOCE e nell'interfaccia).
   - Seconda parte: run (stato dal vivo, storico, statistiche, dettaglio, timeline), approvazioni, memoria, documenti e impostazioni. Dove il motore tiene dati liberi (il compito, il risultato, l'uso grezzo, i dettagli di un evento) il campo resta un oggetto. Lo stato di un passo del piano sconosciuto diventa `pending`. Anche qui le fixture non corrispondevano: limiti senza `max_subagents`, problemi di configurazione senza `params` (così i test leggevano il messaggio inglese invece del testo italiano che l'utente vede), provider mancanti, punteggio di memoria `null` che il backend non manda mai.
   - Terza parte: casa, accesso, risposta di un comando, strumenti, cestino, skill e SISTEMA. Ora ogni route JSON del backend è tipizzata. La risposta di un comando ha un corpo solo, con i campi presenti quando dicono qualcosa (`response_model_exclude_none`). La ricerca nel flight recorder legge ogni riga come la scrive il motore: a una riga di una versione vecchia si aggiungono i campi che le mancano, e una riga che non è un evento non si mostra. In CASA un dispositivo ha sempre `command` e `reading`, che valgono `null` finché non c'è niente.

## Consequences
- Una strada sola per i comandi: ogni miglioramento di `/ask` (streaming, attese, risposta parlata) vale per tutti.
- Una superficie in meno: un ingresso audio e un controllo dell'Origin in meno da mantenere.
- La copertura dell'interfaccia passa da 66 a 65 righe, sempre al 100% (`docs/frontend-coverage.md`).
- Tre test in più in CI tengono il frontend e il backend allineati: le route, gli eventi e le impostazioni non possono più restare senza interfaccia.
- Gli ADR-019 e ADR-021 nominano ancora la WebSocket: sono storia, e restano come sono.
