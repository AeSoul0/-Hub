# ADR-078: Test e CI senza avvisi, con la coverage del frontend (Z10)

## Status
**Accepted** (2026-12-03; Roadmap 3, punto Z10, voci:
- «Coverage con soglie: backend 85% (già presente), frontend 75%»;
- «Zero avvisi nei test»;
- «I test end-to-end (Z2) e quelli dei tempi (Z1) in CI»;
- la proposta di portare sopra il 70% i file deboli del backend.)

## Context
- Il backend aveva già la soglia dell'85% (`--cov-fail-under=85`, ADR-064); il frontend non misurava la coverage.
- La CI riportava «0 warnings», ma solo perché Python nasconde per difetto i `ResourceWarning`: file, socket e processi lasciati aperti. Nell'output di Vitest comparivano 27 righe di errori di jsdom («getContext not implemented») e un avviso di React.
- I test end-to-end di Z2 e quelli dei tempi di Z1 giravano già in CI: i primi nel passo «Browser Smoke (Playwright)», 3 test più i 6 della guardia SSRF; i secondi (`test_timings.py`, `test_overhead.py`) nella suite. Nella suite principale i test del browser vengono saltati di proposito, perché girano in quel passo.

## Decision
1. **Coverage del frontend:**
   - `npm run test:coverage` (provider v8) fallisce sotto il **75%** di righe, istruzioni, rami e funzioni di `src/`. Il passo della CI ora lancia questo comando;
   - prima di questo lavoro le righe coperte erano il 74,6%, e mancavano i test di quattro file che jsdom non sa eseguire:
     - `Orb.tsx` e `StarField.tsx`, che disegnano su canvas;
     - `audio.ts` e `wakeListener.ts`, che usano microfono e Web Audio;
   - **`tests/canvas.test.tsx`** usa un contesto 2D finto che registra i disegni, e anima i fotogrammi a mano. Controlla:
     - che la sfera disegni ogni modo, con lune e scintille;
     - che il cielo parta solo a pagina ferma, resti immobile con `prefers-reduced-motion`, e che entrambi si fermino quando escono dalla pagina;
   - **`tests/webaudio.test.ts`** usa un Web Audio finto e controlla:
     - il livello della voce, la fine del comando dopo il silenzio, il tono, la risposta parlata e la sua interruzione;
     - la parola di attivazione: si sveglia una volta, poi pausa, ripresa e stop, e attende il primo tocco quando il browser tiene l'audio sospeso;
   - ho verificato i test rompendo apposta il codice: senza il rispetto di «movimento ridotto», o senza la cancellazione dei fotogrammi, falliscono.
2. **Zero avvisi:**
   - **pytest:** `filterwarnings = error` in `pytest.ini`, compresi i `ResourceWarning`. È fissato anche `asyncio_default_fixture_loop_scope = function`, che pytest-asyncio segnalava;
   - **Vitest:** un test che scrive su `console.error` o `console.warn` senza aspettarselo fallisce (`tests/setup.ts`). jsdom non ha un canvas 2D, quindi `getContext` dà `null`, come un browser senza canvas.
   - **Windows:** una connessione chiusa finisce di chiudersi solo a un giro successivo del loop (Proactor), mentre pytest-asyncio chiude il loop di ogni test appena il test finisce. Così la connessione restava aperta e veniva segnalata, in un test qualsiasi, quando veniva raccolta. Il backend vero ha un loop che resta acceso, quindi non lo incontra mai.
     - due tentativi generici non sono bastati e allungavano di 3 volte la corsa su Windows: una pausa dopo ogni test asincrono e una garbage collection dopo ogni test;
     - quindi, solo su Windows, si ignorano questi due avvisi (`unclosed <socket.socket`, `unclosed transport <_Proactor`), con un filtro mirato in `tests/conftest.py`. Su Linux restano errori, e una perdita vera si vede lì.
3. **File deboli del backend**, portati sopra il 95% con test nuovi: `resources.py`, `api/tools.py` (cestino e MCP), `home/mqtt.py`, `web_search.py`, `sandbox_skill.py`.

## Problemi trovati e corretti
- **Subagenti rifiutati su un PC con 8 GB** (`resources.py`):
  - la classe del compito si deduceva da parole cercate dentro altre parole: «imagine» contava come «image» (8 GB richiesti), «shopping» come «ping»;
  - qualunque compito con «video» richiedeva 16 GB liberi, quindi sul PC dell'utente, con 7,7 GB, quel subagente veniva sempre rifiutato;
  - un subagente è un ciclo del modello che passa per l'API, dentro il processo del backend: non carica modelli locali. Ora:
    - le parole contano solo intere;
    - la RAM richiesta è quella vera, da 128 MB a 1 GB al massimo;
    - il rifiuto dice quanta RAM è libera e quanta ne serve.
- **Modelli della parola di attivazione lasciati in memoria** (`wakeListener.ts`): se il modello della parola mancava, gli altri due modelli (mel ed embedding) restavano caricati. Ora vengono liberati.
- **App aperte lasciate come processi zombie** (`instant/apps.py`): su Linux e macOS il processo di un'app chiusa restava finché Python non lo raccoglieva per caso. Ora un thread lo raccoglie appena l'app si chiude.
- **Un avviso di React** (pagina SKILL): il campo del link e quello del file erano lo stesso `<input>` riusato, che passava da controllato a non controllato. Ora hanno ciascuno la sua `key`.
- **Nei test:**
  - i server HTTP finti della sandbox e della guardia SSRF non chiudevano il socket;
  - un test degli screenshot apriva un file senza chiuderlo.

## Consequences
- **Frontend:** righe coperte 86,2% (era 74,6%), rami 78,9%, funzioni 77,6%. 33 file di test diventano 35, 249 test diventano 268. Nell'output non resta nessun errore né avviso.
- **Backend:** 1122 test, coverage 90%, nessun avviso nemmeno con i `ResourceWarning` attivi.
- **Un avviso nuovo**, di una libreria o del codice, fa fallire la CI:
  - si corregge la causa;
  - oppure, se viene da una libreria e non si può correggere, si aggiunge un filtro mirato in `pytest.ini`, motivato nella PR.
- **Restano sotto il 70%:**
  - `desktop/postgres.py`, che in CI gira con il PostgreSQL vero;
  - `browser_skill.py`, che richiede Chromium e si prova nel passo «Browser Smoke», che non conta nella coverage;
  - `evaluation/tools.py` e `tool_choice.py`, eseguiti dagli script di valutazione.
