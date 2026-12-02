# ADR-058: Fuzzing delle rotte dallo schema OpenAPI (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z5, voce «Fuzzing delle rotte dallo schema OpenAPI in CI»; `schemathesis` scelto dall'utente).

## Context
- Le rotte avevano test scritti a mano, ma nessuno provava input strani: tipi sbagliati, campi mancanti, testo Unicode, numeri enormi.
- Lo schema OpenAPI (da cui vengono anche i tipi del frontend) descrive ogni rotta, quindi le richieste si possono generare da lì.

## Decision
1. **`tests/security/test_api_fuzz.py`** usa `schemathesis` (dipendenza di sviluppo, solo per i test) e manda le richieste generate attraverso tutta l'app, middleware compresi, con una sessione vera e un database SQLite in memoria:
   - le rotte GET con input validi e non validi;
   - le rotte che scrivono **solo con input non validi**: con quelli validi agirebbero davvero (fermare le run, ruotare la chiave…), mentre quelli non validi devono essere rifiutati.
2. **Il controllo:** nessuna risposta è un 500 (né 501, 502 o 504), e nessuna risposta 5xx mostra l'interno del backend: traceback, driver del database, percorsi dei file. Il 503 resta permesso: è il modo in cui una rotta dice che un servizio non è configurato.
3. **Escluse** le rotte che anche con una richiesta respinta potrebbero uscire dal processo: il portachiavi del sistema, la rete (provider, MQTT, MCP, aggiornamenti, voci, import di skill), le eval complete e lo stream degli eventi. Il motore dietro `/ask` e `/listen` è sostituito da uno finto: qui si provano le rotte, non il modello.
4. 8 esempi per rotta e per modo, con un seme fisso (`derandomize`): circa 12 secondi, sempre gli stessi casi, quindi nessun test che fallisce a caso in CI.

## Scoperta e correzione
- `POST /api/orchestrator/ask`, `/listen` e `POST /api/voice/speak` catturavano ogni eccezione e rispondevano con il suo testo. Un errore del database mostrava al client host e porta di Postgres, e l'errore di una libreria poteva mostrare qualunque cosa contenesse.
- Ora `app/core/public_errors.py` decide cosa esce:
  - gli errori del motore (`AgentEngineError`) e della configurazione dei modelli restano, perché sono scritti per l'utente;
  - ogni altra eccezione va nel log del backend, e il client legge «…: un errore interno; i dettagli sono nel log del backend.».
- `test_backend_messages.py` legge `failure_detail(prefisso, exc)` come il messaggio «prefisso: …», quindi anche questi messaggi hanno la traduzione controllata.

## Consequences
- Due test controllano la correzione: un'eccezione con una stringa di connessione non arriva al client ma finisce nel log, e un errore del motore arriva ancora all'utente.
- Una rotta nuova entra nel fuzzing da sola, appena è nello schema. Se agisce fuori dal processo va aggiunta a `EXCLUDED`, con il motivo.
