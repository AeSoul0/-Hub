# ADR-052: Lo stop ferma anche gli strumenti in un thread (Z4)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z4, voce «Un comando fermato a metà di uno strumento lento si ferma subito»).

## Context
- Fermare una run (il tasto nel Nucleo, FERMA TUTTO) annulla il suo task asyncio. Il passo in corso viene annullato subito (`run_interruptible`, ADR del kill switch).
- Per gli strumenti asincroni basta questo:
  - la sandbox uccide il processo;
  - il browser chiude pagina e Chromium nei suoi `finally`.
- Gli strumenti sincroni invece girano in un thread (`asyncio.to_thread`), e un thread non si annulla da fuori. La run risultava fermata, ma il lavoro continuava in background:
  - la ricerca nei documenti poteva indicizzare file per altri 40 secondi;
  - la ricerca dei file poteva scorrere ancora migliaia di cartelle.
- Un secondo comando poteva così trovare l'indice ancora occupato (`_SYNC_LOCK`).

## Decision
1. **Un segnale di stop per i thread** (`app/core/stopping.py`).
   - `run_stoppable()` avvia la funzione in un thread con un segnale suo, passato con una `ContextVar`.
   - Quando chi aspetta viene annullato, alza il segnale e dà al thread fino a `STOP_GRACE_SECONDS` (3 s) per arrivare al controllo successivo, poi lascia andare l'annullamento. I 3 s sono meno dei 5 s di `CANCEL_GRACE_SECONDS`: la run finisce dopo lo strumento, non prima.
2. **Ogni strumento sincrono passa da lì.** `_execute_registered_tool` usa `run_stoppable` al posto di `asyncio.to_thread`. Lo fanno anche `find_files` e `search_in_files`.
3. **Gli strumenti si fermano tra un'unità di lavoro e la successiva, mai a metà** (`check_stop()`):
   - l'indice dei documenti si ferma tra una cartella e l'altra, tra un file e l'altro e tra un pezzo e l'altro dello stesso file. Ogni file viene salvato da solo: quelli finiti restano, del file in corso non resta niente (la sessione non salvata si annulla) e la prossima ricerca lo riprende;
   - la ricerca dei file si ferma tra una cartella e l'altra, la ricerca nel testo tra un file e l'altro.
4. Fuori da `run_stoppable` il segnale non è mai alzato. La sincronizzazione chiesta dalla pagina DOCUMENTI resta com'è.

## Consequences
- Dopo uno stop il thread finisce entro il tempo di un'unità di lavoro, e il registro di audit segna lo strumento come `CANCELLED`, come prima.
- Il test `tests/unit/test_stopping.py` controlla che:
  - il thread si fermi;
  - una run fermata fermi il suo strumento;
  - la ricerca dei file non legga cartelle dopo lo stop.
- Un test in `test_documents.py` controlla che l'indice tenga i file finiti e niente di quello in corso. Se il segnale non viene alzato, falliscono tutti e quattro (verificato).
- Resta senza controllo interno solo ciò che è una chiamata unica: una ricerca web (DuckDuckGo, che ha già il suo timeout) o la scrittura di un file. Le scritture e gli spostamenti sono una sola operazione e non restano a metà. La ricerca web, se fermata, finisce da sola e la sua risposta si scarta.
