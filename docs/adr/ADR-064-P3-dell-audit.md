# ADR-064: Le correzioni a priorità bassa dell'audit esterno (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z5, voce «Revisione indipendente»). Sono i P3 dell'audit esterno, verificati sul codice. Con ADR-061, 062 e 063 copre tutte le voci dell'audit.

## Decision
1. **Checkpoint firmati della catena di audit** (`app/runtime/audit_chain.py`, migrazione `0005`).
   - **Il problema:** chi può scrivere nel database può riscrivere le righe e ricalcolare tutti gli hash, e la catena da sola resta valida.
   - **La soluzione:** ogni 100 record il link porta anche un HMAC-SHA256 di `seq:record_hash`, con una chiave che non sta mai nel database. Con Docker la chiave è derivata (HKDF) da `AEHUB_VAULT_KEY`; nell'app desktop è `AEHUB_AUDIT_KEY` nel portachiavi, creata al primo uso.
   - **La verifica:** rifiuta una firma sbagliata e, dopo il primo checkpoint firmato, anche una firma mancante. Riscrivere la catena e poi togliere le firme non basta.
   - In SICUREZZA la catena dice fino a quale record è firmata (`signed_through`).
   - Ogni checkpoint finisce anche nel log del backend, fuori dal database.
2. **Idempotenza atomica** (`app/agent_engine/state/idempotency.py`, Tool Gateway).
   - Prima di eseguire uno strumento idempotente, il gateway inserisce una riga `<pending>` con la chiave come primary key. Di due chiamate concorrenti con la stessa chiave solo una la inserisce ed esegue; l'altra aspetta il risultato (fino a 60 s) e lo riceve come `CACHED`.
   - Il claim ha una lease di 15 minuti: quello lasciato da un processo caduto scade.
   - Un errore, uno stop della run o un audit non scritto rilasciano il claim, ma mai un risultato già salvato.
3. **Redirect OAuth di Google** (`app/api/google.py`).
   - `X-Forwarded-Host` vale solo se è un host servito dall'API (`AEHUB_ALLOWED_HOSTS`, lo stesso controllo dell'header Host), e `X-Forwarded-Proto` solo se è http o https.
   - L'origine della pagina a cui Google rimanda deve essere un'origine di ÆHub (`FRONTEND_URL`, `AEHUB_ALLOWED_ORIGINS`): né un header falsificato né il corpo della richiesta possono dirottarla.
4. **Niente TOCTOU sui file** (`app/skills/files_skill.py`).
   - Leggere, cercare, scrivere e sostituire aprono il file con `O_NOFOLLOW`.
   - Dopo l'apertura controllano che il percorso non contenga link e che indichi proprio il file aperto (stesso device e inode).
   - `write_file` crea il file con `O_EXCL`: se nel frattempo è comparso un file, non lo sostituisce.
   - `replace_file` svuota il file solo dopo il controllo.

## Consequences
- Test nuovi:
  - `tests/agent_engine/test_audit_checkpoints.py`: una catena riscritta passa senza chiave e fallisce con la chiave, anche togliendo le firme; la chiave dell'app desktop;
  - `tests/agent_engine/test_idempotency_claim.py`: due chiamate concorrenti eseguono lo strumento una volta sola;
  - `tests/agent_engine/test_google.py`: host e pagine falsificati;
  - `tests/security/test_files_toctou.py`: cartella o file scambiati con un link, file comparso dopo il controllo.
- **Prove a mutazione:**
  - senza il claim, le due chiamate concorrenti eseguono lo strumento due volte;
  - con il vecchio `files_skill`, falliscono 3 test su 5.
- **Limiti:**
  - togliere le ultime righe della catena di audit (troncarla) resta possibile senza una copia esterna. Il log del backend ha i checkpoint;
  - spostare ed eliminare usano ancora percorsi. L'eliminazione va nel cestino e chiede l'approvazione;
  - con `O_EXCL`, se il controllo dopo la creazione fallisce, resta un file vuoto dove il link puntava.
