# ADR-084: Tipi Python in modalità strict

## Status
**Accepted** (2026-12-03). Richiesto dall'utente, dopo la valutazione del progetto: «i tipi Python sono controllati in modo permissivo; questo voglio che sia pulito e che non dia errori».

## Context
- Dopo ADR-081 mypy passava su ogni modulo, ma con una configurazione permissiva:
  - `ignore_missing_imports` era acceso per tutte le librerie;
  - le funzioni senza annotazioni non erano controllate;
  - i generici senza argomenti (`dict`, `set`, `Callable`) erano accettati;
  - un valore `Any` poteva uscire da una funzione dichiarata con un altro tipo.
- **La misura.** Con `--strict` c'erano 172 errori in 61 file. Aggiungendo `main.py`, `desktop.py` e `warn_unreachable` diventavano 198 errori in 64 file. Per tipo:
  - 62 generici senza argomenti;
  - 57 funzioni senza annotazioni;
  - 37 chiamate a funzioni non annotate;
  - 19 `Any` restituiti come tipi precisi;
  - 10 import da moduli che non esportano quel nome;
  - 6 `None` non gestiti;
  - 5 righe irraggiungibili.
- **Le librerie senza tipi.** Senza `ignore_missing_imports` mancano i tipi di cinque librerie:
  - per tre esistono gli stub (`psutil`, `psycopg2`, `jsonschema`);
  - due non hanno né tipi né stub (`faster_whisper`, `onnxruntime`).

## Decision
1. **La configurazione** (`backend/pyproject.toml`):
   - `strict = true` e `warn_unreachable = true`;
   - i file controllati sono tutto `app/`, `main.py` e `desktop.py`, 171 in tutto;
   - `ignore_missing_imports` vale solo per `faster_whisper` e `onnxruntime`, in un override per nome;
   - gli stub `types-psutil`, `types-psycopg2` e `types-jsonschema` sono in `requirements-dev.txt`.
2. **Zero errori, e nessun `# type: ignore` nuovo.** I quattro che c'erano restano, e strict controlla che servano ancora:
   - `os.startfile`, che esiste solo su Windows (2);
   - `Settings()`, che legge i campi dall'ambiente;
   - `__signature__` nel motore delle valutazioni.
3. **Quello che i tipi hanno fatto emergere:**
   - **Il gateway e il principal mancante.** Il contratto (Pydantic) rifiuta un'invocazione senza principal, quindi per mypy il controllo nel gateway era codice morto. Il controllo resta, per un'invocazione costruita senza validazione (`model_construct`), e ora un test (`test_execute_refuses_an_invocation_without_principal`) prova che viene rifiutata prima dello strumento, con l'audit DENY.
   - **Il Critic.** La risposta del provider e il payload sono tipati `object`: i controlli `isinstance` che li verificano sono veri, non irraggiungibili.
   - **L'immagine del comando.** Ora è `Optional[UploadFile]`. Prima per mypy il codice dopo il rifiuto dell'immagine era irraggiungibile. Lo schema OpenAPI dice ora il vero: `image` può essere `null`. `openapi.json`, i tipi del frontend e `docs/api.md` sono rigenerati, e questo è l'unico cambiamento dello schema.
   - **`desktop.py`:**
     - `emit` non si rompe quando il processo non ha uno stdout (`pythonw`);
     - `load_launcher` salta un candidato che non si può caricare, invece di fallire con `AttributeError`.
   - **Google.** Una risposta JSON che non è un oggetto vale `{}` invece di rompere `.get`.
   - **Import dai moduli giusti:**
     - `CallbackAPIVersion` da `paho.mqtt.enums`;
     - `ESPEAK_DATA_DIR` da `piper.phonemize_espeak`;
     - `RoleEnum` da `app.domain.models.identity`;
     - `live_usage` da `runtime_limits`.
   - **L'indice FTS della memoria.** Prima era un `DDL(...).execute_if(...)`, ma `DDL` non è annotato. Ora è una funzione tipata sull'evento `after_create`: lo stesso SQL, solo su PostgreSQL.
   - **`postgres.py`.** Il permesso alla cartella su Windows controlla `os.name` invece di `sys.platform`, che mypy (su Linux) avrebbe trattato come sempre falso.
4. **Le route.** Un'annotazione di ritorno su una route FastAPI diventa il modello della risposta. Per questo:
   - le tre route che rispondono con un'unione di `Response` hanno `response_model=None` (il callback di Google, il lancio desktop, lo stream degli eventi);
   - le altre hanno già un `response_model` esplicito.

## Consequences
- **In CI** un errore di tipo, una funzione senza annotazioni o un generico senza argomenti fa fallire il passo `Type Check (mypy)`, su ogni file di `backend/` tranne i test.
- **Una libreria nuova senza tipi** fallisce finché non si aggiungono i suoi stub, oppure, se non ne ha, il suo nome nell'override.
- **`Any` resta dove è vero:** i dati JSON esterni, gli oggetti delle librerie senza tipi, le dichiarazioni di `RuntimeHost` per i mixin. Strict non lo vieta, ma vieta di farlo passare per un tipo preciso.
- **I test** (`tests/`) e gli script restano fuori dal controllo strict. Sono il passo successivo, se serve.
