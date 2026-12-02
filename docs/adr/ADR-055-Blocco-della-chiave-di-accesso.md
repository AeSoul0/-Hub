# ADR-055: Limite di tentativi e blocco della chiave di accesso (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z5, voce «Accesso protetto: limite di tentativi e blocco temporaneo sulla chiave d'accesso»).

## Context
- Il login (`POST /api/auth/login`) aveva un limite di 5 richieste in 5 minuti per indirizzo. Questo limite:
  - contava anche i login riusciti, quindi chi entrava e usciva più volte veniva fermato;
  - finiti i 5 minuti, ripartiva da capo: chi prova chiavi a caso poteva fare 5 tentativi ogni 5 minuti, per sempre, cioè circa 1.440 al giorno;
  - non diceva quanto aspettare.

## Decision
1. **Contano solo le chiavi sbagliate**, per indirizzo (`app/core/login_guard.py`). La chiave giusta azzera il conteggio. Le chiavi sbagliate più vecchie di 15 minuti si dimenticano.
2. **Dopo 5 chiavi sbagliate l'indirizzo è bloccato per 5 minuti.** Ogni nuovo blocco nelle 24 ore successive raddoppia il tempo: 5, 10, 20, 40 minuti, poi 1 ora (il massimo).
   - Così chi prova a caso fa al massimo una trentina di tentativi al giorno, non più circa 1.440.
   - L'utente che sbaglia per distrazione aspetta al massimo 5 minuti.
3. **Durante il blocco la chiave non si controlla nemmeno**: neanche quella giusta passa. Un tentativo fatto durante il blocco non può riuscire, quindi non dà informazioni.
4. **La risposta è 429**, con l'header `Retry-After` (in secondi) e il messaggio «Troppe chiavi di accesso sbagliate: riprova tra N min.» (o la versione inglese). Il modulo di accesso lo mostra così com'è.
5. **Lo stato sta nella cache:** in Redis, oppure nel processo per l'app desktop. Un riavvio del backend non lo azzera, un riavvio di Redis sì. Ogni blocco finisce anche nel log, come avviso.
6. Il blocco è **per indirizzo, non globale.** ÆHub ascolta solo su `127.0.0.1`, quindi in pratica c'è un indirizzo solo. Un blocco globale non darebbe più protezione, e permetterebbe a chiunque di chiudere fuori l'utente.

## Consequences
- `tests/security/test_login_guard.py` controlla:
  - il blocco dopo 5 chiavi sbagliate e il raddoppio fino a un'ora;
  - che la chiave giusta azzeri il conteggio e che le chiavi sbagliate vecchie si dimentichino;
  - che, sulla rotta, anche la chiave giusta riceva 429 durante il blocco, con `Retry-After` e il messaggio in italiano, e che dopo il blocco si entri.
- `tests/test_auth.py` sostituisce il blocco solo nei suoi test. Prima sostituiva `check_rate_limit` per tutta la sessione dei test, spegnendo anche il limite delle richieste dell'API negli altri test.
- Il limite delle richieste per utente sulle altre rotte (`main.py`) resta com'era.
