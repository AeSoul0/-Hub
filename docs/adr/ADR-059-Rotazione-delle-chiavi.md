# ADR-059: Rotazione della chiave d'accesso e delle chiavi API dal Control Plane (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z5, voce «Rotazione della chiave d'accesso e dei segreti dal Control Plane»; l'utente: «i segreti sono le chiavi API, principalmente, e la chiave d'accesso iniziale»).

## Context
- L'utente avvia ÆHub con il launcher di Windows (N11): il launcher tiene le chiavi nella Gestione credenziali di Windows e a ogni avvio le passa ai container Docker come variabili d'ambiente.
- Il backend, dentro Docker, non può scrivere nella Gestione credenziali del PC. Per questo la rotazione della chiave d'accesso (ADR-030) e il modulo delle chiavi in IMPOSTAZIONI funzionavano solo nell'app desktop, che è sospesa.
- Una regola dell'utente: i segreti non vanno mai in un file in chiaro.

## Decision
1. **Un archivio cifrato nel database** (`app/core/vault.py`, tabella `vault_secrets`, migrazione `0004`) tiene le chiavi cambiate dal Control Plane:
   - AES-256-GCM, con un nonce casuale nuovo per ogni valore;
   - il nome della chiave è il dato associato, quindi un valore non si può spostare sotto un altro nome;
   - la chiave dell'archivio, `AEHUB_VAULT_KEY` (32 byte casuali), la crea il launcher (`setup`, oppure `up` per chi ha già fatto il setup) e la tiene nella Gestione credenziali con le altre. La passa al backend a ogni avvio e **non sta mai nel database**: una copia del database da sola non legge niente.
2. **All'avvio** le chiavi dell'archivio passano nell'ambiente sopra quelle del launcher, perché sono più nuove (cambiate dopo il setup). Se l'archivio non si legge (chiave sbagliata), il backend parte con le chiavi del launcher e scrive un avviso.
3. **Dove si salva una chiave** (`key_store()`): nel portachiavi del sistema nell'app desktop, nell'archivio cifrato con Docker, da nessuna parte altrimenti (in quel caso la rotazione viene rifiutata).
   - Ne seguono la rotazione della chiave d'accesso in SISTEMA, il modulo delle chiavi in IMPOSTAZIONI, nel primo avvio e in VOCE, e il token di Google, che con Docker ora resta salvato invece di dover essere copiato a mano.
4. **Dopo una rotazione** SISTEMA mostra la chiave nuova una volta sola e avvisa che quella salvata dal launcher (`aehub.py login-key`) non vale più. Anche `login-key` lo ricorda.
5. Le chiavi non si rileggono mai dal Control Plane: si sostituiscono soltanto, come prima.

## Consequences
- `tests/agent_engine/test_vault.py` controlla:
  - la cifratura: nel database non c'è nessuna chiave leggibile, un valore non passa sotto un altro nome, una chiave d'archivio sbagliata non legge niente;
  - il caricamento all'avvio sopra l'ambiente, e la partenza con le chiavi del launcher se la chiave d'archivio è sbagliata;
  - la rotazione della chiave d'accesso e il salvataggio di una chiave API con l'archivio, fuori dall'app desktop.
- `tests/unit/test_launcher.py` controlla che la chiave d'archivio si crei una volta sola e arrivi a Docker. `frontend/tests/settings.test.tsx` controlla che il modulo delle chiavi compaia anche con Docker.
- **Limite:** se si perde la Gestione credenziali del PC (Windows reinstallato), si perde anche `AEHUB_VAULT_KEY`, e le chiavi dell'archivio non si leggono più. In quel caso si rifà il setup e si reinseriscono. Il backup cifrato del database (voce successiva di Z5) le tiene comunque cifrate con questa chiave.
