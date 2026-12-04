# ADR-067: The word «Aurora» trained on synthetic voices (Z6)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z6, entry «The word Aurora: an openWakeWord model trained on synthetic samples, generated with Piper in several voices. False alarms per hour and the recognition rate are measured»). The user chose: a script plus a workflow run by hand, and the model as an artifact.

## Decision
1. **`scripts/aurora_wake.py`** holds the parts with no voice and no network:
   - the browser's feature pipeline redone in Python, step by step like `wake.ts` (16 kHz, blocks of 1280 samples, context of 480, mel transformed x/10+2, window of 76 frames, 96-dimension embeddings, 16 vectors and the first 5 scores discarded);
   - a 1536 → 64 → 64 → 1 network in numpy, exported to ONNX with input [1, 16, 96] and output [1, 1], as the page uses it;
   - the two measures: the recognised share and the false alarms per hour, counted as the page counts them (2 s pause after each activation).
2. **`scripts/train_aurora.py`:**
   - Piper says «Aurora» with several voices (Italian and English, 60 speakers of the English libritts_r voice), with different speeds and expressiveness and white, pink or brown noise between 5 and 25 dB;
   - the negatives are sentences without the word and similar words («ora», «allora», «Laura», «aurore», «autore»…);
   - one Italian and one English voice stay out of training. The measures are taken on those, at each VOICE sensitivity (0.7, 0.5, 0.35).
   - The outputs are `aurora.onnx` and `report.json`.
3. **The «Train Aurora» workflow** (`workflow_dispatch`, by hand) runs on GitHub, where Piper's voices can be downloaded. The model and the report stay 30 days as an artifact, and the report also goes in the run's summary.
4. **The model does not enter the repository:** the owner puts it in `<models folder>/wake/aurora.onnx`, as VOICE already says (ADR-041).

## Consequences
- `tests/unit/test_aurora_training.py` checks: resampling, the feature pipeline equal to the browser's, the windows, that the network learns and that its ONNX gives the same scores as numpy with the page's shapes, and the measures' counts.
- `onnx` enters the development dependencies, because it is needed to write the model.
- **Limits:**
  - the noise is synthetic, with no recordings of real rooms;
  - false alarms are measured on synthetic speech, not on hours of real audio.
  The real numbers will come from the microphone test on the PC (entry Z6 [PC]).
- In this container Piper's voices cannot be downloaded (host blocked): the real training runs only in the workflow.
