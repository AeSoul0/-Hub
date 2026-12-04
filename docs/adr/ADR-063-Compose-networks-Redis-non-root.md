# ADR-063: Docker Compose con reti separate, Redis con password, backend non root (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z5, voce «Revisione indipendente»). Sono i P2 dell'audit esterno, verificati sul codice: c'era una sola rete per tutti i servizi, Redis era senza password e il backend girava come root.

## Decision
1. **Tre reti:**
   - `aehub-network`: frontend e backend, con l'uscita verso Internet che serve al backend per i provider;
   - `aehub-data`, `internal: true`: backend, Postgres e Redis, senza uscita. Il frontend non raggiunge né il database né Redis;
   - `aehub-sandbox` (ADR-062): backend e servizio sandbox.
   Postgres e Redis non pubblicano porte sull'host.
2. **Redis con password:**
   - `redis-server --requirepass` con `REDIS_PASSWORD`;
   - il backend la manda nell'URL (`redis://:<password>@redis:6379/0`);
   - la password la crea il launcher in `.env` (`setup`, `up`, `make demo`; le installazioni già esistenti la ricevono al prossimo `up`);
   - senza password Compose si ferma con un messaggio chiaro, come già succede per Postgres.
3. **Backend non root:**
   - l'API gira come `aehub` (uid 1000);
   - il codice resta di root e in sola lettura per lei;
   - scrive solo nella cartella di lavoro, nei modelli della voce, in `/app/state` (il flight recorder, `AEHUB_FLIGHT_RECORDER_PATH`) e nella sua home (cache dei modelli).

## Consequences
- `tests/security/test_compose_hardening.py` controlla le reti, la password di Redis nel comando e nell'URL, e l'utente dell'immagine. `tests/unit/test_launcher.py` controlla la creazione della password.
- In CI il job `docker-images` fa girare l'immagine del backend come `aehub`: migrazioni, caricamento delle skill e Chromium.
- **Linux:** se la cartella di lavoro è stata creata da una versione precedente, che girava come root, può appartenere a root. In quel caso va restituita all'utente con `sudo chown -R 1000:1000 workspace data/voice`. Con Docker Desktop (Windows, macOS) non serve.
- Il flight recorder nel container sta in `/app/state` invece che in `/app`. Come prima, non sopravvive a un container ricreato.
