# ADR-066: Interrompere la voce parlando, e il tempo della voce (Z6)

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
4. **Il tempo della voce** (voce Z6 «dalla fine della frase alla prima parola letta, entro 2 s con un modello cloud»):
   - il Nucleo lo misura per ogni comando detto a voce, dalla fine della registrazione al primo suono della risposta (`voiceClock.ts`);
   - lo manda a `POST /api/system/timings/voice`, e il backend lo tiene con i tempi dei comandi (`voice` in `GET /api/system/timings`, istogramma `aehub_voice_first_word_seconds`);
   - SISTEMA → Tempi delle risposte mostra mediana e 95° percentile contro la promessa di 2 s.
5. **In VOCE** c'è «Interrompi parlando» (attiva o spenta), con la spiegazione e il consiglio delle cuffie per altoparlanti molto alti. Il valore arriva al Nucleo in `GET /api/interface` (`voice.barge_in`).

## Consequences
- **Test:**
  - `frontend/tests/bargeIn.test.tsx`: la regola (parlato vero, eco forte, tosse, inizio della risposta) e il Nucleo, che ferma la lettura e registra; con l'impostazione spenta il microfono non si apre;
  - `tests/agent_engine/test_barge_in.py`: l'impostazione e l'interfaccia.
- **I 2 s si verificano sul PC, con un modello cloud**: qui non c'è audio vero.
  - Oggi la voce parte quando la risposta è completa e accettata (ADR-040). Il tempo è quindi trascrizione, più la risposta intera, più la sintesi della prima frase.
  - Se la misura supera i 2 s, il passo successivo è leggere la prima frase della bozza prima che la risposta finisca. Va contro la regola di ADR-040 (si legge solo la risposta accettata): per questo lo decide l'utente.
- **[PC] Da provare con il microfono vero**, voce Z6 «Prova con il microfono vero»: le soglie vengono da prove senza audio reale e possono cambiare con il PC.
- Con altoparlanti molto alti e un browser senza cancellazione dell'eco, la risposta stessa può interrompersi. Si spegne in VOCE.
