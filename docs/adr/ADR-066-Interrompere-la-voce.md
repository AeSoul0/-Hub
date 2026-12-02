# ADR-066: Interrompere la voce parlando (Z6)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z6, voce «Interruzione: se parli sopra la risposta letta, la lettura si ferma e ÆHub ascolta»).

## Context
- Una risposta letta ad alta voce andava ascoltata fino alla fine: per correggere o cambiare comando bisognava aspettare.
- Mentre ÆHub parla, la parola di attivazione è in pausa (ADR-041), perché la voce stessa non deve svegliarla.

## Decision
1. **Il microfono si apre solo mentre una risposta viene letta** (`useBargeIn`, con la voce accesa e `AEHUB_BARGE_IN=on`, il valore predefinito):
   - usa la cancellazione dell'eco e la riduzione del rumore del browser (`echoCancellation`, `noiseSuppression`);
   - nella pagina si legge solo il volume: niente viene registrato o inviato.
2. **Quando c'è voce sopra la risposta** (`BargeInWatch`):
   - il volume del microfono deve superare la soglia del parlato (0,18) e il 60% del volume della risposta, cioè l'eco che resta dopo la cancellazione;
   - deve durare almeno 350 ms, con pause di al massimo 250 ms. Una tosse o un clic non bastano;
   - i primi 400 ms della risposta non contano, mentre la cancellazione dell'eco si adatta.
3. **Poi** la lettura si ferma subito, insieme alla frase in corso e a quelle dopo (`interrupt`, un `AbortSignal` sulla riproduzione). Il microfono registra il nuovo comando come dopo la parola di attivazione, e la registrazione finisce da sola quando l'utente smette di parlare.
4. **In VOCE** c'è «Interrompi parlando» (attiva o spenta), con la spiegazione e il consiglio delle cuffie per altoparlanti molto alti. Il valore arriva al Nucleo in `GET /api/interface` (`voice.barge_in`).

## Consequences
- **Test:**
  - `frontend/tests/bargeIn.test.tsx`: la regola (parlato vero, eco forte, tosse, inizio della risposta) e il Nucleo, che ferma la lettura e registra; con l'impostazione spenta il microfono non si apre;
  - `tests/agent_engine/test_barge_in.py`: l'impostazione e l'interfaccia.
- **[PC] Da provare con il microfono vero**, voce Z6 «Prova con il microfono vero»: le soglie vengono da prove senza audio reale e possono cambiare con il PC.
- Con altoparlanti molto alti e un browser senza cancellazione dell'eco, la risposta stessa può interrompersi. Si spegne in VOCE.
