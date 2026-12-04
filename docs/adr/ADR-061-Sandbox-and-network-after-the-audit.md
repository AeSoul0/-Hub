# ADR-061: Sandbox e richieste del browser dopo l'audit esterno (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z5, voce «Revisione indipendente»). Le scoperte vengono da un audit statico fatto da un altro LLM, verificato sul codice prima di correggere.

## Context
- **Sandbox (`app/workers/sandbox.py`):** `communicate()` teneva in memoria tutto quello che il codice stampava, e il limite arrivava solo dopo. Il limite `-m` vale per la memoria del container, non per quanto il container stampa: un ciclo di `print` poteva riempire la memoria del backend per tutti i 30 secondi.
- Allo scadere del tempo veniva ucciso solo il client `docker run`, mentre il container restava acceso.
- Il codice girava come root dentro il container (l'immagine python non ha un altro utente predefinito).
- **Browser (`app/skills/browser_skill.py`):** il controllo SSRF risolveva il nome e verificava l'indirizzo, poi la connessione lo risolveva di nuovo. Un nome poteva rispondere «pubblico» al controllo e «privato» alla connessione (DNS rebinding).

## Decision
1. **Limite durante l'esecuzione:** stdout e stderr vengono letti a blocchi da 64 KB, fino a 1 MB per flusso (`MAX_OUTPUT_BYTES`). Oltre il limite il run si ferma subito. Il risultato tiene il primo MB e lo dice («Output stopped: it went over 1024 KB.»), con codice di uscita 137.
2. **Nessun container orfano:** ogni container ha un nome suo (`aehub-sandbox-<casuale>`). Dopo un timeout, un superamento del limite, un errore o lo stop della run, il container viene tolto con `docker rm -f`. Un run finito da solo lo toglie `--rm`.
3. **Non root:** `--user 65534:65534` (nobody). Restano cap-drop ALL, root in sola lettura, no-new-privileges, AppArmor, nessuna rete, limiti di memoria, CPU e processi.
4. **DNS pinning per il browser** (`app/core/pinned_proxy.py`): a ogni navigazione si apre un proxy usa-e-getta su 127.0.0.1, e Chromium manda lì tutte le connessioni, comprese quelle verso loopback (`<-loopback>`). Il proxy risolve il nome una volta, controlla tutti gli indirizzi con `SSRFProtector` e si collega proprio all'indirizzo controllato.
   - HTTPS passa con CONNECT, quindi TLS resta da capo a capo con il nome del sito (SNI e certificato invariati).
   - HTTP passa con l'header Host invariato, una richiesta per connessione.
   - Un indirizzo non pubblico riceve 403.
   - Il controllo delle rotte resta com'era, come primo livello.

## Consequences
- `tests/security/test_sandbox_limits.py` fa girare `_run_process` con un processo Python locale, senza Docker, quindi i test girano ovunque. Controlla:
  - che un flusso infinito si fermi al limite e prima del timeout, su stdout e su stderr;
  - che il timeout tolga il container;
  - che un run normale tenga output e codice di uscita;
  - i flag del comando (`--user`, `--name`, nessuna rete).
- Con Docker disponibile, `test_sandbox_runs_as_nobody` controlla che `id -u` sia 65534.
- `tests/security/test_browser_ssrf.py`:
  - `test_the_connection_uses_only_the_checked_address`: tutti i controlli prima della connessione rispondono «pubblico», come farebbe un nome che cambia risposta, e il server privato resta comunque irraggiungibile. Prova a mutazione: senza il proxy il test fallisce («private secret» arriva).
  - Un altro test parla col proxy direttamente.
- **Effetto visibile:** come nobody si scrive solo in `/tmp`, com'era già di fatto (root in sola lettura). La scrittura in `/usr` adesso dà «Permission denied» invece di «Read-only file system».
- **Restano aperti** (vedi il fact check dell'audit):
  - reti Docker separate e password di Redis;
  - backend non root nel suo container;
  - la sandbox quando ÆHub gira in Docker (oggi funziona solo con l'app desktop).
