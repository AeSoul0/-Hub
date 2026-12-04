# ADR-073: Banco di prova della scelta degli strumenti (Z8)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z8, voce «Un caso di eval per ogni strumento, che verifica che venga scelto quello giusto»).

## Context
- All'inizio di una run l'indice delle skill (ADR-021) sceglie dal testo del compito i 6 strumenti che il modello vede. Uno strumento che non viene scelto non si può chiamare: per la run è come se non esistesse.
- La suite degli agenti provava la scelta solo per pochi strumenti. Uno strumento nuovo, oppure una descrizione o degli esempi cambiati, potevano rendere uno strumento introvabile senza che la CI lo vedesse. Due esempi trovati lavorando su Z7: «update it» non portava a `save_semantic_memory` (ADR-072), e «Do I have any appointments tomorrow?» non portava a niente.
- Alcuni strumenti esistono solo con una configurazione: le app (`open_app`), la domotica (`home_*`) e il browser.

## Decision
1. **`evals/tool_selection/requests.json`:** per **ogni** strumento di ÆHub, quattro richieste naturali, due in italiano e due in inglese, che hanno bisogno di quello strumento. Oggi sono 37 strumenti e 148 richieste. Ne restano fuori solo gli strumenti del piano, che ogni run vede comunque.
2. **La misura** (`backend/app/evaluation/tool_choice.py`, `evals/run_tool_choice.py`):
   - usa il registro vero, con tutte le skill native come all'avvio, e la selezione vera (`select_tools`, k = 6);
   - per gli strumenti che dipendono dalla configurazione o dal PC imposta due app, due dispositivi, il browser installato e nessun container, così il banco di prova è uguale su ogni macchina;
   - una richiesta passa quando il suo strumento è tra quelli scelti;
   - se nessuna parola della richiesta corrisponde a uno strumento, il prodotto li mostra tutti. La richiesta conta come mancata, perché l'indice non l'ha scelta, e il resoconto lo indica a parte (`fallback_rate`).
3. **Il gate** (passo «Tool Choice Benchmark Gate» della CI, baseline `evals/tool_choice_baseline.json`) fallisce se:
   - uno strumento non ha richieste, cioè è nuovo e senza casi;
   - ci sono richieste per uno strumento che non esiste più;
   - la precisione scende sotto la baseline o sotto 0,95;
   - una richiesta che prima sceglieva il suo strumento non lo sceglie più.
4. **Difetto trovato e corretto:** `calendar_list_events` non aveva esempi inglesi per «appointments» e «schedule». Ora la precisione è il 100%.

## Consequences
- **Test:** `tests/unit/test_tool_choice_bench.py` controlla:
  - ogni strumento, compresi quelli che dipendono dalla configurazione, viene scelto per le sue richieste;
  - il gate vede strumenti mancanti, strumenti sconosciuti, cali e richieste perse;
  - una richiesta che non corrisponde a niente conta come mancata.
- **Uno strumento nuovo** porta con sé le sue quattro richieste nella stessa PR, altrimenti la CI fallisce.
- **Cosa misura:** se il modello **vede** lo strumento giusto, non se lo sceglie davvero fra quelli che vede. Quella scelta la provano la suite degli agenti con il modello scritto e il controllo settimanale con i modelli veri (N9).
