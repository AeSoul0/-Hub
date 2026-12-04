# ADR-082: Confini delle risorse dei container

## Status
**Accepted** (2026-12-03). Richiesto dall'utente con il log «Chiusura dei 4 gap di ottimizzazione», verificato sul codice prima di cominciare. Completa l'ADR-039 (N8, peso delle immagini).

## Context
- **Nessun servizio di `docker-compose.yaml` aveva un limite di memoria.** Un processo che cresceva, per esempio un modello caricato o una perdita, poteva prendersi tutta la RAM di un PC da 7,7 GB.
- **PostgreSQL girava con la configurazione di default:** 128 MB di buffer e 64 MB di memoria condivisa di Docker.
- **Python non poteva salvare il bytecode.** Il backend gira come `aehub`, sul codice in sola lettura, con `PYTHONDONTWRITEBYTECODE=1`, e così ricompilava ogni modulo a ogni avvio.
- **Due correzioni al log:**
  - il codice dell'agente non gira nel servizio `sandbox`, ma in container usa-e-getta che il servizio lancia, ognuno con i propri limiti (ADR-062). Al servizio quindi basta poco;
  - con `AEHUB_BROWSER=1` il backend tiene anche Chromium, quindi 768 MB erano troppo pochi come default.
- **La pagina VOICE** mostrava già download e RAM di ogni modello di Whisper.

## Decision
1. **Un tetto di memoria per ogni servizio,** senza swap oltre il tetto (`memswap_limit` uguale a `mem_limit`):

   | Servizio | Tetto | Variabile | Perché |
   | --- | --- | --- | --- |
   | backend | 1 GB | `AEHUB_BACKEND_MEM` | Whisper `base`, Piper, Chromium se c'è. `oom_score_adj` 500, `pids_limit` 512 |
   | postgres | 1 GB | `AEHUB_POSTGRES_MEM` | 256 MB di buffer più l'ordinamento. `oom_score_adj` 250: sotto pressione cede prima il backend, e i dati restano su |
   | frontend | 256 MB | `AEHUB_FRONTEND_MEM` | il server di Next.js |
   | redis | 128 MB | — | il bus degli eventi, i limiti di frequenza, i contatori dei login. `--maxmemory 96mb`, `allkeys-lru`, aggiunti alla `--requirepass` che c'era già |
   | sandbox | 256 MB | — | lancia i container, non esegue codice |

   Il totale è circa 2,6 GB, su un PC da 7,7 GB.
2. **PostgreSQL** gira con:
   - `shared_buffers=256MB`, `work_mem=16MB`, `maintenance_work_mem=128MB`;
   - `effective_cache_size=768MB`, `max_wal_size=512MB`;
   - `shm_size: 256mb`, per le query parallele.
3. **Il bytecode si compila nell'immagine** (`python -m compileall`):
   - il codice dell'app deve compilare tutto;
   - i pacchetti sono tollerati: un file che un pacchetto porta come dato può non compilare, e resta com'è.
4. **VOICE** dice ora che su un PC da 8 GB bastano `tiny` o `base`, e che `medium` e i `large` chiedono di alzare `AEHUB_BACKEND_MEM`.
5. **Il frontend resta su `node:26-alpine`.** Il runtime ONNX della parola di attivazione è WebAssembly e gira nel browser, non in Node; l'immagine di Next.js non usa moduli nativi. Alpine pesa meno di bookworm-slim. Avere due basi diverse è una scelta voluta, non una svista.

## Consequences
- **Verificato qui:**
  - `docker compose config` è valido, e mostra i tetti in byte;
  - `tests/security/test_compose_hardening.py` controlla:
    - che ogni servizio abbia il suo tetto, senza swap;
    - che sotto pressione ceda il backend prima di PostgreSQL;
    - che Redis abbia LRU e password;
    - che PostgreSQL abbia i buffer da 256 MB.
- **Solo in CI e sul PC:**
  - la build delle immagini (job `docker-images`) e la compilazione del bytecode;
  - il consumo reale (`docker stats`) e la prova di una perdita di memoria fermata nel suo container. In questo ambiente di sviluppo non c'è un demone Docker.
- **Whisper `medium` col tetto di default** non si carica: il backend si ferma per memoria e Docker lo riavvia. La pagina VOICE e `docs/configuration.md` dicono di alzare `AEHUB_BACKEND_MEM`.
- **Redis toglie una chiave poco usata solo oltre i 96 MB.** Lì stanno il bus degli eventi, i limiti di frequenza e i contatori dei login sbagliati (`login_guard`). Sono pochi byte ciascuno, con una scadenza: ci vorrebbero milioni di chiavi per arrivare al tetto.
