# ADR-114: SETTINGS in everyday words, the technical settings under Advanced

## Status
**Accepted** (2026-12-16). Roadmap point 14: every setting in everyday words with a line of explanation, grouped, with sensible automatic values, and the technical options under **Advanced**. Everything renamed or moved is listed below.

## Context
- SETTINGS showed its settings by the backend's groups: "Default models and local server", "Budget and limits", "Engine". "Engine" mixed what an owner changes (short answers, instant commands) with what only a developer should (context budget, circuit breaker).
- Many names were the code's ("Forced role", "Context budget (tokens)", "Errors before skipping a model"), and the choices showed raw values (`on`, `xhigh`, `fast_worker`).
- An Italian keyboard writes "0,9": a share or a number typed that way was refused with "Enter a number".

## Decision
- **Where each setting sits** is one list, `settingsSections.ts`: *How Aurora answers*, *Spending*, *Message attachments*, and *Advanced* (closed), split into *Models and local server*, *Safety limits of a run*, *The model's working memory*, *Models that fail*, *Roles, prices and apps as JSON*. A setting of the page's groups that no list names still shows, under *Advanced → Other*; `tests/unit/test_settings_sections.py` fails if one is missing or placed twice, or lacks its words in either language.
- **Each section has a line** on what it is for; each Advanced part has its own Save.
- **The names** are in everyday words (table below); the stored names (`AEHUB_…`) and values do not change, so nothing stored, no `.env` and no backend message changes.
- **Choices in words**: `on`/`off` → "on"/"off" ("attivo"/"spento"), `auto` → "automatic", `xhigh` → "very high", `max` → "maximum", the roles by their names. The value saved is still the option itself.
- **A decimal comma** in a number or a share ("0,9") is sent as "0.9". A price pair keeps its comma, which separates input and output.

### Sections renamed or moved

| Before | Now |
|---|---|
| Check | What needs fixing |
| Providers and models (link) | AI services and models |
| Keys | AI service keys |
| Models by role | Which model does what |
| Default models and local server | *How much the models think* → How Aurora answers; the rest → Advanced → Models and local server |
| Prices | Model prices; *the price of a model without a price* → Advanced → Models and local server |
| Budget and limits | Spending (monthly budget, warning, cost of a run, the plan confirmations); time, tool errors, changed files, subagents, approval time → Advanced → Safety limits of a run |
| Engine | Short answers, instant commands, prompt cache → How Aurora answers; context budget, summaries, compaction, context windows → Advanced → The model's working memory; circuit breaker → Advanced → Models that fail |
| ADVANCED · JSON OF ROLES AND PRICES | Advanced → Roles, prices and apps as JSON |

### Settings renamed

| Setting | Before (en / it) | Now (en / it) |
|---|---|---|
| `OPENAI_MODEL` | Default model / Modello predefinito | Model for the roles without their own / Modello dei ruoli senza modelli propri |
| `AEHUB_MODEL_EFFORT` | Model effort / Impegno dei modelli | How much the models think / Quanto ragionano i modelli |
| `AEHUB_FORCE_ROLE` | Forced role / Ruolo forzato | Always use one role / Usa sempre lo stesso ruolo |
| `AEHUB_LOCAL_BASE_URL` | Local server / Server locale | Address of your local models / Indirizzo dei tuoi modelli locali |
| `AEHUB_DEFAULT_MODEL_PRICE` | Price of a model without a price / Prezzo di un modello senza prezzo | Price assumed for a model with no known price / Prezzo supposto per un modello senza prezzo noto |
| `AEHUB_BUDGET_WARNING_RATIO` | Budget warning threshold / Soglia di avviso del budget | Warn me when this share of the budget is spent / Avvisami quando ho speso questa parte del budget |
| `AEHUB_RUN_TIMEOUT_SECONDS` | Active time of a run / Tempo attivo di una run | Longest working time of a run / Tempo massimo di lavoro di una run |
| `AEHUB_RUN_MAX_FAILED_TOOL_CALLS` | Failed tools per run / Tool falliti per run | Tool errors before a run stops / Errori degli strumenti prima che una run si fermi |
| `AEHUB_RUN_MAX_FILES_MODIFIED` | Files modified per run / File modificati per run | Files a run may change / File che una run può modificare |
| `AEHUB_RUN_MAX_SUBAGENTS` | Subagents per run / Sub-agenti per run | Helpers a run may start (subagents) / Aiutanti che una run può avviare (sub-agenti) |
| `AEHUB_PLAN_CONFIRM_COST` | Confirm a plan estimated over (USD) / Conferma un piano stimato oltre (USD) | Ask me before a plan that costs more than (USD) / Chiedimi prima di un piano che costa più di (USD) |
| `AEHUB_PLAN_CONFIRM_MINUTES` | Confirm a plan estimated over (minutes) / Conferma un piano stimato oltre (minuti) | Ask me before a plan that takes longer than (minutes) / Chiedimi prima di un piano che dura più di (minuti) |
| `AEHUB_APPROVAL_TTL_SECONDS` | Lifetime of an approval / Durata di un'approvazione | Time to answer an approval / Tempo per rispondere a un'approvazione |
| `AEHUB_BREAKER_THRESHOLD` | Errors before skipping a model / Errori prima di saltare un modello | Errors in a row before trying the next model / Errori di fila prima di provare il modello successivo |
| `AEHUB_BREAKER_COOLDOWN_SECONDS` | Pause of a skipped model / Pausa di un modello saltato | How long a failing model is set aside / Per quanto un modello che sbaglia resta da parte |
| `AEHUB_CONTEXT_BUDGET` | Context budget / Budget di contesto | Text sent to the model in one request / Testo mandato al modello in una richiesta |
| `AEHUB_SNAPSHOT_EVERY` | Calls between two summaries / Chiamate tra due riassunti | Steps before the oldest are summarized / Passi prima di riassumere i più vecchi |
| `AEHUB_CONTEXT_COMPACT_AT` | Compact the conversation at / Compatta la conversazione al | Tidy up the conversation when the model's memory is this full / Riordina la conversazione quando la memoria del modello è piena al |
| `AEHUB_MODEL_CONTEXT` | Context windows (JSON) / Finestre di contesto (JSON) | Memory size of each model (JSON) / Memoria di ogni modello (JSON) |
| `AEHUB_TERSE_STYLE` | Short writing / Scrittura sintetica | Short, direct answers / Risposte brevi e dirette |
| `AEHUB_PROMPT_CACHE` | Prompt cache / Cache del prompt | Reuse what the model already read (cheaper) / Riusa quello che il modello ha già letto (costa meno) |
| `AEHUB_INSTANT_COMMANDS` | Instant commands / Comandi istantanei | Recognize simple commands without the model / Riconosci i comandi semplici senza il modello |

Earlier in the roadmap (PR #314, ADR-106): SETTINGS → *Limits per provider* moved to USAGE → *Limits per provider*.

## Consequences
- An owner finds what they would change in the first sections; the rest stays out of the way, with automatic values.
- The backend's messages that name a place ("SETTINGS → Models → …") still point to the AI services part, which keeps its place.
- The VOICE page, already in everyday words, is unchanged.
- **Tests**: `frontend/tests/settings.test.tsx` (the sections, the choices in words, Advanced closed, a save under Advanced, the decimal comma); `tests/unit/test_settings_sections.py`; `tests/desktop/test_desktop_settings_words.py` (the order of the sections, Advanced closed, "attivo" stored as "on", "0,9" stored as 0.9, a save under Advanced, no overflow, in Italian at 360 px and English at 1280 px).
