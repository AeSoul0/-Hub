# ADR-066: Interrupting the voice by speaking, and the voice's time (Z6)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z6: "Interruption: if you speak over the answer being read, the reading stops and ÆHub listens").

## Context
- An answer read aloud had to be heard to the end: to correct it or change command, one had to wait.
- While ÆHub speaks, the wake word is paused (ADR-041), because the voice itself must not wake it.

## Decision
1. **The microphone opens only while an answer is read** (`useBargeIn`, with the voice on and `AEHUB_BARGE_IN=on`, the default). It uses the browser's echo cancellation and noise suppression (`echoCancellation`, `noiseSuppression`); the page reads only the volume: nothing is recorded or sent.
2. **When there is a voice over the answer** (`BargeInWatch`):

   | Condition | Value |
   |---|---|
   | Microphone volume | Over the speech threshold (0.18) and over 60% of the answer's volume, the echo left after cancellation |
   | Duration | At least 350 ms, with pauses of at most 250 ms: a cough or a click is not enough |
   | Start of the answer | The first 400 ms do not count, while echo cancellation adapts |

3. **Then** the reading stops at once, the current sentence and the following ones too (`interrupt`, an `AbortSignal` on playback). The microphone records the new command as after the wake word, and the recording ends on its own when the user stops speaking.

```mermaid
sequenceDiagram
    participant V as Voice (answer being read)
    participant M as Microphone (volume only)
    participant N as Nucleo
    V->>M: answer playing, echo cancelled
    M->>N: volume > 0.18 and > 60% of the answer's, ≥ 350 ms
    N->>V: interrupt: stop this and the next sentences
    N->>M: record the new command until the speaker stops
    N->>N: /api/orchestrator/listen
```

4. **The voice's time** (Z6 item: "from the end of the sentence to the first word read, within 2 s with a cloud model"):
   - the Nucleo measures it for every spoken command, from the end of the recording to the answer's first sound (`voiceClock.ts`);
   - it sends it to `POST /api/system/timings/voice`, and the backend keeps it with the command times (`voice` in `GET /api/system/timings`, histogram `aehub_voice_first_word_seconds`);
   - SYSTEM → Response times shows the median and 95th percentile against the 2 s promise.
5. **In VOICE** there is "Interrupt by speaking" (on or off), with the explanation and the advice to use headphones with very loud speakers. The value reaches the Nucleo in `GET /api/interface` (`voice.barge_in`).

## Consequences
- **Tests:** `frontend/tests/bargeIn.test.tsx` (the rule: real speech, strong echo, a cough, the answer's start; and the Nucleo, which stops the reading and records; with the setting off the microphone does not open); `tests/agent_engine/test_barge_in.py` (the setting and the interface).
- **The 2 s are verified on the PC, with a cloud model:** there is no real audio here.
  - At the time the voice started when the answer was complete and accepted (ADR-040), so the time was transcription, plus the whole answer, plus the synthesis of the first sentence.
  - If the measure exceeds 2 s, the next step is to read the draft's first sentence before the answer ends. It goes against ADR-040's rule (only the accepted answer is read): so it is the user's decision. ADR-079 later made it: final text is said sentence by sentence while it is written.
- **[PC] To try with the real microphone**, Z6 item "Try with the real microphone": the thresholds come from tests without real audio and may change with the PC.
- With very loud speakers and a browser with no echo cancellation, the answer itself can interrupt itself. It is turned off in VOICE.
