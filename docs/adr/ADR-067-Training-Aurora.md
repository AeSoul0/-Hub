# ADR-067: La parola «Aurora» addestrata su voci sintetiche (Z6)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z6, voce «La parola Aurora: un modello openWakeWord addestrato su campioni sintetici, generati con Piper in più voci. Si misurano i falsi allarmi per ora e la percentuale di riconoscimento»). L'utente ha scelto: uno script più un workflow da lanciare a mano, e il modello come artefatto.

## Decision
1. **`scripts/aurora_wake.py`** contiene le parti senza voce e senza rete:
   - il flusso di feature del browser rifatto in Python, passo per passo come `wake.ts` (16 kHz, blocchi da 1280 campioni, contesto di 480, mel trasformato x/10+2, finestra di 76 frame, embedding da 96, 16 vettori e i primi 5 punteggi scartati);
   - una rete 1536 → 64 → 64 → 1 in numpy, esportata in ONNX con ingresso [1, 16, 96] e uscita [1, 1], come la usa la pagina;
   - le due misure: la percentuale riconosciuta e i falsi allarmi per ora, contati come li conta la pagina (pausa di 2 s dopo ogni attivazione).
2. **`scripts/train_aurora.py`:**
   - Piper dice «Aurora» con più voci (italiano e inglese, 60 parlanti della voce inglese libritts_r), con velocità ed espressività diverse e rumore bianco, rosa o marrone tra 5 e 25 dB;
   - i negativi sono frasi senza la parola e parole simili («ora», «allora», «Laura», «aurore», «autore»…);
   - una voce italiana e una inglese restano fuori dall'addestramento. Su quelle si misura, a ogni sensibilità di VOICE (0,7, 0,5, 0,35).
   - Escono `aurora.onnx` e `report.json`.
3. **Il workflow «Train Aurora»** (`workflow_dispatch`, a mano) gira su GitHub, dove le voci di Piper si scaricano. Il modello e il report restano 30 giorni come artefatto, e il report finisce anche nel riepilogo della run.
4. **Il modello non entra nel repository:** il proprietario lo mette in `<cartella dei modelli>/wake/aurora.onnx`, come già dice VOICE (ADR-041).

## Consequences
- `tests/unit/test_aurora_training.py` controlla: il ricampionamento, il flusso di feature uguale al browser, le finestre, che la rete impari e che il suo ONNX dia gli stessi punteggi di numpy con le forme della pagina, e i conteggi delle misure.
- `onnx` entra nelle dipendenze di sviluppo, perché serve a scrivere il modello.
- **Limiti:**
  - il rumore è sintetico, senza registrazioni di ambienti veri;
  - i falsi allarmi si misurano su parlato sintetico, non su ore di audio vero.
  I numeri veri li darà la prova col microfono sul PC (voce Z6 [PC]).
- In questo container le voci Piper non si scaricano (host bloccato): l'addestramento vero gira solo nel workflow.
