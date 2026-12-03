# ADR-083: Documentazione generata (Z11)

## Status
**Accepted** (2026-12-03). Roadmap 3, punto Z11, «Documentazione a 10». Le tre voci:
- «Screenshot nella guida, generati da Playwright e aggiornati in CI»;
- «Una lingua per pubblico: quanto è per l'utente in italiano, quanto è tecnico in inglese. Da confermare con l'utente»;
- «Documentazione delle API generata dallo schema OpenAPI».

## Context
- **La guida (`docs/guida.md`) non aveva immagini.**
- **Le API erano descritte solo dallo schema OpenAPI**, che serve ai tipi del frontend (Z3) ma non si legge.
- **Le lingue oggi sono miste:**
  - in italiano: la guida, `usage.md` (che però è per chi scrive codice), `installation.md`, l'inizio di `development.md` e gli ADR;
  - in inglese: il README, `configuration.md` e il resto di `development.md`.

## Decision
1. **`python scripts/screenshots.py --url …`** riprende le pagine vere:
   - **le pagine** sono quelle della build di produzione;
   - **il backend è quello vero,** dentro lo script, su un SQLite in memoria, con la sessione del proprietario e alcune impostazioni di esempio (modelli, budget), senza chiavi e senza rete. Il browser chiede le API e risponde il backend: ogni pagina mostra quello che vedrebbe un utente al primo avvio;
   - **le pagine riprese sono sei:** Nucleo, Primo avvio, IMPOSTAZIONI, VOCE, DOCUMENTI e RUN, a 1440×900, in italiano, con il movimento ridotto;
   - **le immagini sono JPEG**, intorno ai 100 KB l'una, in `docs/images/`, e la guida le mostra nelle sue sezioni;
   - **lo stream degli eventi resta aperto** come con un backend acceso. Una risposta sola farebbe vedere le pagine «offline»;
   - **una richiesta alla volta:** il database in memoria è una sola connessione SQLite, e due thread insieme la facevano andare in crash (segmentation fault).
2. **Le immagini nella CI:** il passo «Guide Screenshots (Z11)» le riprende a ogni esecuzione e le carica come artifact `guide-screenshots`, da confrontare con quelle committate.
   - Non vengono confrontate pixel per pixel, perché font e rendering cambiano tra le macchine.
   - Per aggiornare la guida si lancia lo script e si committano le immagini.
3. **`python scripts/api_docs.py`** scrive [`docs/api.md`](../api.md) dallo schema:
   - una sezione per area (il tag della route);
   - per ogni route il metodo, il percorso, cosa fa (la docstring), i parametri, cosa prende e cosa risponde;
   - alla fine tutti gli schemi, con i collegamenti.

   La CI controlla che il file corrisponda allo schema (`--check`, accanto a `export_openapi.py --check`).
4. **`tests/unit/test_docs.py`** controlla che:
   - `docs/api.md` corrisponda allo schema e abbia ogni route;
   - ogni immagine della guida esista;
   - ogni pagina ripresa sia nella guida;
   - nessuna immagine superi i 400 KB.

## Un difetto trovato dagli screenshot
- **Quattro chiavi erano in inglese nelle pagine in italiano:** SpaceXAI, client id e client secret OAuth di Google, account Google. Il catalogo del frontend non aveva le loro voci, e le pagine mostravano il testo del backend.
- **Ora le hanno.** Un test (`tests/unit/test_secret_labels.py`) controlla che ogni chiave elencata dal backend abbia la sua voce in inglese e in italiano. Senza la correzione, il test fallisce.

## La lingua per pubblico: da decidere
- **La voce è «da confermare con l'utente».** Applicarla vorrebbe dire:
  - il README e la guida in italiano, perché sono per chi usa ÆHub;
  - `usage.md`, `installation.md`, `development.md`, `configuration.md` e `docs/api.md` in inglese, perché sono per chi lo sviluppa;
  - gli ADR sono decisioni prese in italiano con l'utente, e resterebbero così.
- **Non l'ho fatto senza la sua conferma.** I file restano nella lingua di oggi; `docs/api.md` nasce in inglese.

## Consequences
- **Una route cambiata senza rigenerare `docs/api.md`** fa fallire la CI.
- **Una pagina cambiata** si vede nell'artifact della CI. La guida va aggiornata a mano, con lo script.
- **Gli screenshot mostrano il primo avvio** (chiavi mancanti, run bloccate): è quello che un utente nuovo vede, e la guida lo spiega.
