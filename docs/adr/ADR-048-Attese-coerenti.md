# ADR-048: Attese coerenti con la complessità della richiesta (Z1)

## Status
**Accepted** (2026-11-30; Roadmap 3, punto Z1). Copre la risposta che non annulla più la run, la misura dei tempi per fase (Z1-A) e la classe mostrata nel Nucleo all'arrivo del comando (Z1-B).

## Context
- Il Nucleo manda un comando con `POST /api/orchestrator/ask` (o `/listen` per la voce), con `delivery=live`, e riceve il resto via SSE.
- L'orchestratore avvolgeva la run in `asyncio.wait_for(..., AEHUB_ANSWER_TIMEOUT_SECONDS)`, 45 secondi. Allo scadere la run veniva **annullata**, anche se il suo limite di tempo è `AEHUB_RUN_TIMEOUT_SECONDS`, cioè 900 secondi.
- Quindi un compito agentico (un piano di più passi, ADR-047) che durava più di 45 secondi falliva a metà. Una domanda semplice e un compito lungo avevano la stessa attesa massima, mentre dovrebbero averne diverse. ADR-029 lo segnalava già come limite da rivedere.

## Decision
1. **L'attesa della richiesta non ferma più la run.**
   - Un comando live che dopo `AEHUB_ANSWER_TIMEOUT_SECONDS` è ancora in corso fa rispondere alla richiesta `{"working": true}` (`orchestrator.STILL_WORKING`).
   - La run continua fino al suo limite.
   - Quando finisce, la risposta arriva come evento `answer.final` (o `answer.failed`) con il `command_id` del comando.
2. **Anche una richiesta che se ne va** (la pagina chiusa, un proxy che la taglia) lascia la run in corso, e la fine arriva come evento.
3. **Un comando non live** (WebSocket, chiamate senza `delivery=live`) non ha questa attesa: nessuno ne segue gli eventi, quindi la richiesta dura quanto la run, entro il limite della run. Prima veniva annullato dopo 45 secondi.
4. **Nel Nucleo** una risposta `working` è trattata come una richiesta tagliata da un proxy (502/504):
   - una riga di sistema dice «Ci vuole più tempo: ÆHub continua a lavorare e la risposta arriverà qui.»;
   - le bozze, il piano e gli eventi della run continuano a comparire;
   - per un comando vocale, ciò che è stato sentito compare subito e non viene ripetuto alla fine.

### I tempi per fase (Z1-A)
5. **Ogni comando del Nucleo ha un cronometro** (`app/agent_engine/timings.py`, `CommandTiming` in un `ContextVar`).
   - Lo apre l'orchestratore e lo chiude quando il comando finisce, anche se finisce dopo la sua richiesta.
   - I punti da cui passa ogni comando aggiungono il loro tempo:
     - **l'adapter del modello:** il tempo di ogni richiesta, che finisce in «model», oppure in «critic» se arriva dentro `timing_phase("critic")`, aperto intorno alla verifica del Critic;
     - **il Tool Gateway:** il tempo di ogni strumento, in «tools»;
     - **gli eventi della run e la bozza:** il primo segno visibile (uno strumento in uso, un'approvazione, il piano, un subagente) e la prima parola della risposta.
6. **La classe del comando viene da ciò che ha fatto:**

   | Classe | Quando |
   | --- | --- |
   | `instant` | un comando istantaneo, senza modello |
   | `simple` | nessuno strumento |
   | `tools` | uno strumento diverso da quelli del piano |
   | `agentic` | un piano (`plan.updated`) |

   La risposta a un'approvazione detta in una parola resta fuori dalle mediane, perché riprende un lavoro già iniziato.
7. **Ogni classe ha una promessa** (`TARGETS`, proposta della Roadmap 3, da confermare con l'utente):

   | Classe | Primo segno visibile | Comando intero |
   | --- | --- | --- |
   | `instant` | entro 0,3 s | entro 0,3 s |
   | `simple` | entro 1,5 s | entro 5 s |
   | `tools` | entro 2 s | dipende dal compito |
   | `agentic` | entro 5 s | dipende dal compito |

8. **Dove si vedono i tempi:**
   - gli ultimi 500 comandi restano in memoria;
   - `GET /api/system/timings` (solo amministratore) dà mediana e 95° percentile per classe: del comando intero, del primo segno e della prima parola, e del tempo di modello, Critic e strumenti;
   - in Control Plane → SISTEMA, la sezione «Tempi delle risposte» li confronta con la promessa: «rispettata», «superata», oppure «nessun dato»;
   - Prometheus ha `aehub_command_seconds`, `aehub_command_first_visible_seconds` e `aehub_command_phase_seconds`.
   - Contano solo i comandi finiti bene. Quelli falliti o fermati sono contati a parte.

### Cosa vede subito il Nucleo (Z1-B)
9. **La classe prevista arriva prima di qualunque chiamata al modello.** Appena un comando live passa all'engine (cioè non è istantaneo e non risponde a un'approvazione), l'orchestratore pubblica `answer.class` con:
   - il `command_id`;
   - la previsione: `simple` se lo smistamento sceglie triage o fast worker (`triage_role`, sul solo testo), altrimenti `long`;
   - la stima: la mediana dei comandi già finiti con la stessa previsione, `null` la prima volta.

   La previsione resta nel cronometro del comando, e così la stima impara da ciò che i comandi poi hanno fatto davvero.
10. **Il Nucleo la mostra al posto della bozza finché la bozza non c'è:**
    - «Sto rispondendo» oppure «Ci lavoro: potrebbe richiedere più passi»;
    - «di solito circa 1 min 20 s», se c'è una stima;
    - «12 s finora», aggiornato ogni secondo.

    La riga sparisce quando arriva la bozza o la risposta.

### Il tempo aggiunto da ÆHub, controllato in CI (Z1-C)
11. **`tests/agent_engine/test_overhead.py`** fa girare il motore vero (loop, Tool Gateway, guardrail, Critic, Context Manager, memoria) sull'ambiente delle eval.
    - Il modello è quello scritto della suite, che impiega 0,2 s per richiesta come farebbe un provider.
    - Il tempo aggiunto da ÆHub è il comando intero meno modello e strumenti. Deve stare sotto 0,4 s per richiesta al modello, sia per una risposta semplice sia per una con strumento; in locale misura 40–90 ms per comando.
    - Un comando veloce mandato mentre ne gira uno lento finisce nel suo tempo, e quello lento continua.
12. **`test_an_instant_command_keeps_its_promise`** (`test_instant_commands.py`): un comando istantaneo, con Tool Gateway e audit, ha come mediana meno dei 0,3 s promessi.
13. **Entrambi girano su Linux e su Windows** (`build-and-test`, `backend-windows`).

## Consequences
- I compiti lunghi arrivano in fondo. La loro durata massima è quella della run (`AEHUB_RUN_TIMEOUT_SECONDS`), che si cambia in IMPOSTAZIONI, e FERMA TUTTO li ferma come prima.
- `AEHUB_ANSWER_TIMEOUT_SECONDS` ora dice solo per quanto la richiesta aspetta prima di lasciare la risposta all'evento. Il valore resta 45 secondi.
- Una run seguita in background resta legata al processo del backend: un riavvio la interrompe come prima. La ripresa dopo un riavvio è Z4.
- **I tempi si perdono a ogni riavvio del backend**: sono in memoria. Bastano per la stima e per vedere l'andamento; Prometheus li conserva se lo si usa.
- **Il cronometro non rallenta i comandi:** sono somme in memoria e qualche contatore Prometheus.
- **La previsione è solo un'indicazione:** viene dal testo, come lo smistamento. Un comando previsto «semplice» che poi usa strumenti finisce nella classe «con strumenti», e la sua durata entra nella stima dei «semplici», che così riflette ciò che succede davvero.
