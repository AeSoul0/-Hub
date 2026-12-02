# ADR-060: Backup cifrato del database e ripristino (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z5, voce «Backup cifrato del database e ripristino, con una prova di ripristino in CI»; l'utente: «il più intuitivo possibile, ma molto sicuro»).

## Context
- Tutto quello che ÆHub sa (memoria, conversazioni, run, impostazioni, documenti indicizzati, audit) sta nel database. Non c'era modo di salvarlo né di riportarlo indietro dall'interfaccia.

## Decision
1. **Dall'interfaccia, in SISTEMA → BACKUP:**
   - «Scarica il backup» chiede una passphrase, due volte, di almeno 12 caratteri. Il browser scarica `aehub-backup-AAAA-MM-GG.aehub`;
   - «Ripristina un backup» chiede il file, la passphrase e la casella «Ho capito: i dati attuali vengono sostituiti».
   Non servono comandi, Docker o cartelle da scegliere.
2. **Il file** (`app/system/backup.py`) è fatto così:
   - una riga magica, poi un'intestazione JSON in chiaro (data, revisione dello schema, righe per tabella, parametri di scrypt, nonce), poi il contenuto cifrato;
   - la chiave viene dalla passphrase con **scrypt** (N=2^17, r=8, p=1, sale casuale di 16 byte): ogni tentativo costa circa 128 MB e un terzo di secondo, quindi provare passphrase a caso è lentissimo;
   - **AES-256-GCM** con un nonce casuale; la riga magica e l'intestazione sono dati associati. Un byte cambiato ovunque, anche nell'intestazione, o una passphrase sbagliata, e il file viene rifiutato tutto: mai un ripristino a metà;
   - dentro, le righe di tutte le tabelle tranne le sessioni, in JSON compresso. Le chiavi dell'archivio (ADR-059) restano cifrate con `AEHUB_VAULT_KEY` anche lì.
3. **Il ripristino:**
   - si fa solo da un backup della **stessa revisione dello schema**, altrimenti viene rifiutato prima di toccare qualcosa;
   - sostituisce tutte le tabelle in **una sola transazione**: se qualcosa va storto, non cambia niente;
   - chiude tutte le sessioni, anche la propria: si rientra con la chiave di accesso;
   - scrive nell'audit chi ha fatto il backup e chi il ripristino.
4. La passphrase passa solo nel corpo della richiesta, sulla rete locale (loopback), e non viene mai salvata né scritta nel log. Solo il proprietario può fare backup e ripristino.

## Consequences
- **Prova di ripristino in CI** (`tests/database/test_backup_restore.py`, su PostgreSQL con pgvector): un database riempito con righe di ogni tipo di colonna (testo, date, enum, binari, embedding) viene salvato e ripristinato in un database nuovo. Tutte le righe tornano uguali e le sessioni no.
- `tests/agent_engine/test_backup.py` controlla:
  - che senza passphrase il file non mostri niente;
  - che un file alterato o una passphrase sbagliata vengano rifiutati;
  - che una revisione diversa e una passphrase sbagliata non cambino niente;
  - il giro completo e le rotte (solo il proprietario, la conferma, il cookie tolto).
- `frontend/tests/backup.test.tsx` controlla il modulo: passphrase lunga e ripetuta, conferma, errori detti all'utente.
- La fixture dei database PostgreSQL usa-e-getta passa in `tests/database/conftest.py`, per i test delle migrazioni e per questo.
- **Limite:** un backup ripristinato su un altro PC porta con sé le chiavi dell'archivio, ma cifrate con la `AEHUB_VAULT_KEY` del PC di partenza. Lì non si leggono, il backend lo dice nel log e parte con le chiavi del launcher: si reinseriscono dal Control Plane.
