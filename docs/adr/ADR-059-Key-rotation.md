# ADR-059: Rotating the access key and the API keys from the Control Plane (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z5: "Rotation of the access key and of the secrets from the Control Plane"; the user: "the secrets are mainly the API keys, and the initial access key").

## Context
- The user starts ÆHub with the Windows launcher (N11): the launcher keeps the keys in Windows Credential Manager and passes them to the Docker containers as environment variables at every start.
- Inside Docker, the backend cannot write to the PC's Credential Manager. So rotating the access key (ADR-030) and the keys form in SETTINGS worked only in the desktop app, which is suspended.
- A rule of the user's: secrets never go in a plain-text file.

## Decision
1. **An encrypted store in the database** (`app/core/vault.py`, table `vault_secrets`, migration `0004`) keeps the keys changed from the Control Plane:

   | Property | Detail |
   |---|---|
   | Cipher | AES-256-GCM, a new random nonce for every value |
   | Binding | The key's name is the associated data, so a value cannot be moved under another name |
   | Store key | `AEHUB_VAULT_KEY` (32 random bytes), made by the launcher (`setup`, or `up` for those who already ran setup), kept in Credential Manager with the others, passed to the backend at every start, and **never in the database**: a copy of the database alone reads nothing |

2. **At start-up** the store's keys go into the environment over the launcher's, because they are newer (changed after setup). If the store cannot be read (wrong key), the backend starts with the launcher's keys and logs a warning.
3. **Where a key is saved** (`key_store()`):

   | Where ÆHub runs | Store |
   |---|---|
   | Desktop app | The system keyring |
   | Docker | The encrypted store |
   | Anything else | Nowhere: rotation is refused |

   The access key rotation in SYSTEM, the keys form in SETTINGS, the first run and VOICE, and Google's token follow it; with Docker, Google's token now stays saved instead of being copied by hand.
4. **After a rotation** SYSTEM shows the new key once and warns that the one saved by the launcher (`aehub.py login-key`) no longer works. `login-key` says so too.
5. Keys are never read back from the Control Plane: they are only replaced, as before.

```mermaid
flowchart LR
    L["Launcher<br/>(Windows Credential Manager)"] -- "keys + AEHUB_VAULT_KEY<br/>as environment" --> B[Backend in Docker]
    CP[Control Plane: rotate / replace a key] --> B
    B -- "AES-256-GCM, name as associated data" --> V[(vault_secrets in the database)]
    V -- "at start-up, over the launcher's" --> B
```

## Consequences
- `tests/agent_engine/test_vault.py` checks the encryption (no readable key in the database, a value cannot pass under another name, a wrong store key reads nothing); loading at start-up over the environment, and starting with the launcher's keys when the store key is wrong; rotating the access key and saving an API key with the store, outside the desktop app.
- `tests/unit/test_launcher.py` checks that the store key is made once and reaches Docker. `frontend/tests/settings.test.tsx` checks that the keys form shows with Docker too.
- **Limit:** if the PC's Credential Manager is lost (Windows reinstalled), `AEHUB_VAULT_KEY` is lost too, and the store's keys can no longer be read. Then setup is run again and the keys entered again. The encrypted database backup (the next Z5 item) keeps them encrypted with this key all the same.
