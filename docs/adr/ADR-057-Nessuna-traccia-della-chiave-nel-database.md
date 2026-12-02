# ADR-057: Nessuna traccia della chiave nel database (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z5, voce «Revisione indipendente: una security review completa del codice…»; prima scoperta della revisione).

## Context
- Al primo login `open_admin_session` creava l'utente `admin` con `hashed_password` uguale allo SHA-256 di `AEHUB_SECRET_KEY`, senza sale.
- Nessuna parte del codice lo rileggeva: il login confronta la chiave stessa, in tempo costante.
- Una copia del database (un dump, un backup, voce di Z5) bastava quindi a provare chiavi fuori linea, senza il limite sulle chiavi sbagliate (ADR-055).
- In più, dopo una rotazione, nel database restava l'hash della chiave vecchia.
- La chiave non ha una lunghezza minima. Una chiave scelta a mano può essere corta e la rotazione da SISTEMA esiste solo in modalità desktop.

## Decision
1. **Nessun hash della chiave nel database:** l'utente nuovo ha `hashed_password = "!"`, a cui nessuna chiave corrisponde. La colonna resta perché è obbligatoria.
2. **La migrazione `0003` cancella gli hash già salvati,** scrivendo `"!"` in tutte le righe di `users`.
3. **Avviso all'avvio** se la chiave ha meno di 16 caratteri. La chiave corta non viene rifiutata, così nessuna installazione si ferma all'aggiornamento; nel frattempo vale il limite sulle chiavi sbagliate. Una chiave ruotata ha 43 caratteri.

## Consequences
- `tests/agent_engine/test_key_storage.py` controlla che dopo il login il database non contenga l'hash della chiave, e la regola della chiave corta.
- `tests/database/test_migrations.py` (in CI, con Postgres) porta il database fino alla revisione `0003`.
