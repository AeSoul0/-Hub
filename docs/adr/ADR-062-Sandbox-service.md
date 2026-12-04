# ADR-062: La sandbox come servizio separato quando ÆHub gira in Docker (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z5, voce «Revisione indipendente»; l'utente: «sì, creane uno separato se si usa Docker»).

## Context
- La sandbox (ADR-061) lancia `docker run`.
- Con l'app desktop il backend gira sul PC e trova Docker Desktop.
- Con Docker Compose il container del backend non ha né il client Docker né il socket, quindi `python_execute` e `shell_command` fallivano.
- Dare il socket al backend vorrebbe dire dare il controllo del Docker del PC a tutto il backend: modelli, strumenti, rete, chiavi.

## Decision
1. **Un servizio `sandbox` in Compose** (`backend/sandbox.dockerfile`, `app/workers/sandbox_service.py`):
   - è l'unico container con il socket Docker;
   - l'immagine contiene solo il client Docker, pydantic e i due file della sandbox: niente chiavi, niente database, niente altro del backend.
2. **Una rete tutta sua:**
   - `aehub-sandbox` è `internal: true`, senza uscita verso l'esterno, e la condividono solo backend e sandbox;
   - il servizio non pubblica porte.
3. **La richiesta sceglie solo codice, tipo (python o shell) e timeout** (1–120 s).
   - Il comando `docker run` lo costruisce il servizio, con gli stessi limiti di ADR-061: nessuna rete, nobody, root in sola lettura, memoria, CPU e processi.
   - Un backend compromesso può solo eseguire codice nella sandbox, come può già fare l'agente con l'approvazione.
   - Ogni altro campo è rifiutato (422).
   - Al massimo 4 run insieme (poi 429), corpo fino a 256 KB.
4. **Il token `AEHUB_SANDBOX_TOKEN`:**
   - lo crea il launcher in `.env`, come la password di Postgres, perché lo leggono due container (`setup`, `up`, `make demo`; anche le installazioni già esistenti, al prossimo avvio);
   - viene confrontato in tempo costante;
   - senza token il servizio rifiuta tutto.
5. **Il backend** usa il servizio quando c'è `AEHUB_SANDBOX_URL`, che Compose imposta. Altrimenti (app desktop) chiama Docker direttamente, come prima. Un servizio che non risponde diventa un errore dello strumento, non un crash.
6. **All'avvio il servizio scarica l'immagine della sandbox**, così la prima esecuzione non va in timeout per il download.

## Consequences
- `tests/security/test_sandbox_service.py`:
  - token obbligatorio (assente, sbagliato o vuoto lato servizio);
  - richieste con immagine, flag o timeout fuori limite rifiutate;
  - corpo troppo grande;
  - il client del backend che passa dal servizio senza mai chiamare Docker;
  - il file Compose: solo la sandbox ha il socket, la sua rete è interna e la condivide solo il backend.
- `tests/unit/test_launcher.py`: il token viene creato una volta sola, anche da `up` per le installazioni vecchie. I test non toccano più il `.env` del checkout.
- **In CI** (job `docker-images`) l'immagine vera gira con il socket del runner:
  - senza token: 401;
  - con il token, `id -u` dà 65534 e il nome a dominio non si risolve (nessuna rete);
  - una stampa infinita si ferma al limite (137);
  - alla fine non resta nessun container della sandbox acceso.
- **Rischio accettato:** chi controlla il servizio sandbox controlla Docker sul PC. Per questo il servizio fa una cosa sola, non ha segreti e non è raggiungibile da fuori. Il container del servizio gira come root, perché il socket di Docker Desktop lo richiede.
- `AEHUB_DOCKER_SOCKET` cambia il percorso del socket se serve. Il valore predefinito `/var/run/docker.sock` vale per Docker Desktop su Windows e macOS e per Linux.
- Nella pagina Strumenti, «Docker disponibile» è vero anche quando c'è il servizio.
