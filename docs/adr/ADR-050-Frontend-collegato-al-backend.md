# ADR-050: Frontend collegato a tutto il backend (Z3)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z3). Prima parte: la WebSocket `/ws/orchestrator` (punto 1). Le altre parti di Z3 si aggiungono qui quando arrivano.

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

## Consequences
- Una strada sola per i comandi: ogni miglioramento di `/ask` (streaming, attese, risposta parlata) vale per tutti.
- Una superficie in meno: un ingresso audio e un controllo dell'Origin in meno da mantenere.
- La copertura dell'interfaccia passa da 66 a 65 righe, sempre al 100% (`docs/frontend-coverage.md`).
- Gli ADR-019 e ADR-021 nominano ancora la WebSocket: sono storia, e restano come sono.
