# ADR-041: Wake word in the page (N2)

## Status
**Accepted** (2026-11-26; Roadmap 2, item N2, requested by the user)

## Context
- **Before, a voice command needed a press** of the microphone or the space bar.
- **The user chose** to start with a ready-made openWakeWord word. «Aurora» can come later with a model of its own, with no code change.
- **Constraints:** no audio stored or sent before the word; off by default; light, because the PC has 7.7 GB of RAM; no external service.

## Decision

```mermaid
flowchart LR
    Mic[Microphone] --> R[Resampler, 16 kHz]
    R --> Mel[Mel spectrogram every 80 ms]
    Mel --> Emb[Embedding of the last 76 frames, 96 values]
    Emb --> W[Word score from the last 16 embeddings]
    W -- "≥ threshold" --> Rec[Record the command until the speaker stops]
    Rec --> L["/api/orchestrator/listen, delivery=live"]
    W -- "below" --> Mic
```

### 1. Recognition in the browser
- The Nucleo page runs openWakeWord's pipeline with onnxruntime-web 1.31.1 (WebAssembly, one thread): `Resampler`, then `WakePipeline` in `lib/nucleo/wake.ts`, as in the diagram.
- No audio leaves the page until the word is heard: not even to the backend.
- The engine loads only when a word is chosen (dynamic import).

### 2. The backend serves the models: `GET /api/voice/wake/{model}` (`app/voice/wake.py`)

| Model | Source |
|---|---|
| The two feature models (`melspectrogram`, `embedding_model`) and the chosen word | The only files served |
| Ready-made words (`hey_jarvis`, `alexa`, `hey_mycroft`) | Downloaded once from openWakeWord's v0.5.1 release and checked against a pinned SHA-256, before storing and before serving |
| «aurora» | The user's own file, in `<AEHUB_VOICE_MODELS_DIR>/wake/aurora.onnx`. When it is missing, the answer says where to put it, and the configuration check warns (`voice_wake_model_missing`) |

### 3. Settings

| Setting | Values |
|---|---|
| `AEHUB_WAKE_WORD` | `off` (default), or a word |
| `AEHUB_WAKE_SENSITIVITY` | `low` / `medium` / `high`: threshold 0.7, 0.5 or 0.35 |

They change from the VOICE page ("Wake word"); `GET /api/interface` passes them to every page, which updates at once. With the voice off, the Nucleo does not listen.

### 4. In the Nucleo
- **When it hears the word:** a short sound, then it records as with the button. The recording ends on its own (`CommandEndWatch`): 1.2 s of silence after speech, 6 s with no speech, or 20 s in all. Then `/api/orchestrator/listen` with `delivery=live` (N1).
- **Listening pauses** while it records, sends or speaks: the answer read aloud cannot wake it, and it starts again from new audio.
- **A 2-second pause** between two wake-ups.
- **An indicator under the bar:** listening; paused; "touch the page" when the browser holds the audio suspended; an error with its reason.

### 5. CSP of the pages served by the backend
`script-src` adds `'wasm-unsafe-eval'`. It allows compiling WebAssembly, not `eval()`.
- **ScriptProcessorNode instead of AudioWorklet:** a worklet is a module loaded from a URL, and the CSP and the static export make it fragile.

## Consequences
- **The same scores as openWakeWord.** With the same 16 kHz samples and the real models, the TypeScript pipeline's scores match the Python openwakeword 0.6.0 library: largest difference 3·10⁻⁶ after warm-up. A synthetic "hey jarvis" (espeak-ng) reaches 0.995; an Italian sentence without the word 0.001.
- **Tried in the real app** (Chromium, with an audio file instead of the microphone: 3 s of silence, "hey jarvis", then "accendi la luce della cucina"): listening 3.3 s after opening; the word heard about 1 s after it was said; the command recorded and ended on its own; `/listen` called with `delivery=live`; the answer shown and listening resumed. With 13 s of Italian sentences without the word: no wake-up.
- **Cost measured here** (headless Chromium, no GPU):

  | | |
  |---|---|
  | CPU | about 13% of one core more, about 6% of it for the models alone |
  | RAM | about 130–200 MB more in the page's process, almost all of it the WebAssembly engine; onnxruntime's memory options do not change it |
  | When | Only with a word chosen and the Nucleo open |
  | Download | The `.wasm` file (15 MB) is in the frontend image and the static export, but is downloaded only when needed |

- **Tests:** `tests/agent_engine/test_wake_word.py` (settings, pinned hashes, downloaded once and checked, what the route serves, «aurora», interface and notice); `frontend/tests/wake.test.tsx` (the pipeline with fake models, resampling, threshold and pause, the end of the command, the flow in the Nucleo); `frontend/tests/voice.test.tsx` (the VOICE page section).
- **Not verified:** a real microphone and voice on the user's PC. The ready-made words are English: with an Italian accent the sensitivity may need raising.

## Alternatives considered

| Alternative | Why not |
|---|---|
| Recognition in the backend (audio streamed over a WebSocket, Python onnxruntime already loaded) | Less RAM in the browser, but the audio would always leave the page, even from a phone on the LAN |
| Vosk with a one-word grammar | Recognises «Aurora» with no training, but heavier (Italian model and library), and not a real wake word. Not chosen by the user |
| Training «Aurora» here | Hours of compute and uncertain quality without trying it on the PC. Postponed: dropping in the file and choosing «aurora» is enough |
| AudioWorklet | More modern, but needs a module served as a separate file (decision 5) |
