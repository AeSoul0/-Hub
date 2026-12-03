# ADR-081: Controllo del codice Python e modularità del motore

## Status
**Accepted** (2026-12-03). Richiesto dall'utente:
- «Controllo del codice Python: codice morto o inutilizzato, ottimizzazioni e bug; pulizia dei 40 moduli che mypy lascia passare; poi il voto su 100 con le sottosezioni su 10»;
- il log «Refactoring modularità `agent_engine`», verificato sul codice prima di cominciare.

## Context
- **mypy** controllava ogni modulo, ma 40 moduli erano esclusi per 147 errori già noti:
  - soprattutto colonne SQLAlchemy dichiarate alla vecchia maniera (`Column(...)` su `declarative_base()`), che mypy non sa leggere;
  - poi i mixin del runtime, che usano metodi definiti l'uno nell'altro.
- **La verifica del log sulla modularità.** Le righe citate erano esatte:
  - `timings.py:320`, `model_input.py:26`, `context.py:230` e `:441`, `routing.py:43`;
  - `runtime.py` aveva 1.679 righe;
  - il `core` importava `agent_engine` 18 volte, di cui 14 dentro le funzioni di `settings_service`.

  Una precisazione: guardando solo gli import in cima ai file non c'era nessun ciclo. I cicli esistevano solo contando gli import dentro le funzioni, che servivano proprio a nasconderli. Contandoli, erano 3 gruppi:
  - 15 moduli del motore;
  - `core/interface`, `voice/engines` e `voice/wake`;
  - `home/devices` e `home/store`.

  Il ciclo della voce non veniva dalla logica della parola di attivazione dentro `core/interface`, come diceva il log, ma dalle lingue delle voci ElevenLabs.

## Decision
1. **mypy su tutto, senza eccezioni.** La lista dei 40 moduli è tolta. Gli errori sono 0 su 180 file:
   - i modelli usano `Mapped[...] = mapped_column(...)` e `DeclarativeBase` (SQLAlchemy 2.0). **Lo schema è identico:** il DDL PostgreSQL di tabelle, colonne, vincoli, indici e default, confrontato prima e dopo, non cambia di una riga;
   - i mixin del runtime derivano da `RuntimeHost`, che dichiara (solo per mypy) quello che usano l'uno dell'altro;
   - `_check_execution_arguments` restituisce il Principal, e i tipi `Optional` sono quelli veri;
   - un accessor tipato per il client Redis dell'event bus.
2. **I livelli:**
   - `app/contracts/` contiene i modelli e gli errori del motore, che il core e il motore condividono;
   - `app/llm_config/` contiene provider, prezzi, ruoli e catene del routing;
   - `guardrails` passa in `app/core`;
   - **il core non importa più il motore.** Quello che il core deve chiamare dopo un cambio di impostazioni (reset del motore, del grafo Aurora, dei circuit breaker) il motore lo registra con `on_engine_rebuild`.
3. **Zero cicli di import, contando anche quelli dentro le funzioni:**
   - `classes.py`: `SIMPLE_ROLES`, `READ_ONLY_TOOLS` e `command_guess`, fuori da `timings` e `runtime`;
   - `render.py`: `render_block`;
   - `plan_view.py`: la vista del piano, senza importare la skill;
   - `load_devices` passa nello store di `home`;
   - `voice/languages.py`: le lingue delle voci ElevenLabs.
4. **`runtime.py` da 1.679 a 993 righe:**
   - nel file resta il ciclo della run;
   - il verdetto del Critic va in `runtime_critic.py`;
   - l'avvio di una run in `runtime_start.py`;
   - i pezzi condivisi del ciclo in `runtime_loop.py`.

   Il traguardo del log era «circa 700». Le 300 righe in più sono il ciclo stesso (`_run_attempt`, `_run_proposals`): dividerlo vorrebbe dire riscriverlo, e il log stesso lo sconsigliava.
5. **`tests/unit/test_layering.py`** fa fallire la CI se:
   - il core importa il motore, anche dentro una funzione;
   - `contracts` o `llm_config` importano un livello sopra di loro;
   - nasce un ciclo di import in `app/`.

   Il controllo usa l'algoritmo di Tarjan e conta anche gli import pigri. L'ho verificato aggiungendo apposta un import vietato: il test fallisce.
6. **Un bug corretto:** l'endpoint dei comandi accettava un'immagine, la leggeva tutta in memoria senza limite e poi la buttava, passando al motore solo il testo. Il Nucleo non manda immagini. Ora l'API risponde 422 con il motivo.
7. **Codice morto:** vulture, al 60% di confidenza, non trova funzioni o classi inutilizzate. I suoi avvisi sono:
   - route di FastAPI e campi di Pydantic, usati dal framework;
   - i metodi di un `TypeDecorator` di SQLAlchemy;
   - `setup_telemetry`, che si usa in `main.py`, fuori da `app/`.

## Il voto: 85/100

| Area | Voto | Perché |
| --- | --- | --- |
| Correttezza | 8 | Un bug vero (l'immagine persa) più alcuni casi limite di tipo (un `config_value` vuoto nei limiti, il `returncode` della sandbox). Il gate delle valutazioni passa senza regressioni. |
| Tipi | 9 | mypy pulito su ogni modulo, senza eccezioni. Non 10 perché `check_untyped_defs` è spento e `ignore_missing_imports` è acceso. |
| Codice morto | 9 | Niente di inutilizzato oltre agli agganci dei framework. |
| Architettura | 8 | Zero cicli, livelli controllati da un test. `runtime.py` resta a 993 righe. |
| Complessità | 7 | Media A (3,6), ma 17 funzioni sono di grado D–F. Le peggiori: `run_case` delle valutazioni (72), `PolicyEngine.authorize_tool` (40), `ToolGateway.execute` (37), `check_configuration` (34), `ContextManager.build` (31). |
| Test | 9 | 1.162 test, coverage del 91%, nessun avviso, anche su Windows. |
| Sicurezza statica | 9 | bandit pulito (severità media e alta). Guardrail e politica in un punto solo. |
| Prestazioni | 9 | Il gate dei tempi passa con margini di 8 volte su Linux. I limiti di memoria dei container sono il passo successivo (fix di ottimizzazione). |
| Stile | 9 | ruff pulito, intestazioni `@file`/`@description` ovunque, nomi coerenti. |
| Documentazione del codice | 8 | Ogni modulo dice cosa fa e perché. Le funzioni più lunghe chiederebbero sotto-funzioni con un nome. |

## Consequences
- **Un errore di tipo nuovo, ovunque,** fa fallire la CI. Non c'è più una lista di moduli da cui toglierlo.
- **Un import che risale dal core al motore,** o un ciclo nuovo, fa fallire `test_layering.py`.
- **Dove fare patch nei test:** i test e il motore delle valutazioni fanno patch di `skill_registry` in `runtime_start` e `runtime_tools`, ed `EventDispatcher` e `AgentStateManager` nei loro moduli.
- **Prossimo, per la complessità:** dividere `run_case`, `authorize_tool` e `ToolGateway.execute` in passi con un nome, come è stato fatto per `runtime.py`.
