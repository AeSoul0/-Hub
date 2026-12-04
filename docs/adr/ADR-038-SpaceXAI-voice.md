# ADR-038: The SpaceXAI (xAI) voice

## Status
**Accepted** (2026-11-26, the user's request: "add the option of using SpaceXAI TTS to connect to the API", with two fixed voices and the language always given)

## Context
- **The available voices:**
  - Piper, on the computer;
  - ElevenLabs, in the cloud, optional (ADR-024).
- **What the user chose:** SpaceXAI TTS, that is xAI's speech synthesis API (`https://api.x.ai/v1/tts`).
  - **Price:** pay as you go, $15 per million characters, no subscription.
  - **Voices:** `eve` (energetic and cheerful, British accent) and `altair` (formal, elegant, "premium").
  - **Languages:** English, Italian and French, always with the code and never `auto`.
- **Estimated cost,** with answers of about 500 characters:

  | Answers per day | Per month |
  |---|---|
  | 10 | about $2.25 |
  | 60–65 | about $15 |
  | 100 | about $22.50 |

  The cost of the model that writes the answers is separate.

## Decision
1. **A third engine,** `AEHUB_TTS_ENGINE=spacexai`.
   - `AEHUB_SPACEXAI_VOICE` accepts only `eve` (default) or `altair`.
   - `AEHUB_SPACEXAI_LANGUAGE` accepts only `it` (default), `en` or `fr`: any other value, `auto` included, is refused.
   - The key is `XAI_API_KEY`, in the system keyring like the others:
     - from the desktop app with `PUT /api/desktop/secrets`;
     - otherwise with `python scripts/aehub.py setup`, then passed to Docker.
2. **The request:** `POST /v1/tts` with `Authorization: Bearer`, and in the body:
   - `text`, `voice_id`, `language`;
   - `output_format` with codec `mp3`, 24 kHz, 128 kbit/s.

   The response is the audio itself.
3. **Like ElevenLabs:**
   - **Piper as the fallback.** Piper speaks when:
     - the key is missing;
     - SpaceXAI answers with an error;
     - the answer is over 2,500 characters (`MAX_CLOUD_CHARS`), also so as not to pay for a long text better read.
   - **The preview** on VOICE shows the real error, without falling back to Piper.
   - **Notice:** the configuration check warns when SpaceXAI is chosen without a key (`voice_spacexai_key_missing`).
4. **Language and costs:**
   - The voice's language is the one chosen, and the ADR-034 notice compares it with the interface.
   - The VOICE page shows the price and the monthly estimate.
   - The backend log records the characters and the cost of each sentence.

## Consequences
- **Where the text goes:** the text of the answers read aloud goes to xAI's servers; the microphone stays local.
- **Not verified live.** From here `api.x.ai` and its documentation cannot be reached, and there is no key.
  - The request format comes from an open-source integration that uses the same API (Home Assistant, `ha-spacexai`).
  - It must be tried with the real key, with the preview on VOICE.
- **Tests:**
  - `tests/agent_engine/test_voice_spacexai.py`;
  - `frontend/tests/voice.test.tsx`: the choice of engine, voice, language, key and estimate.

## Alternatives considered
- **The whole voice catalogue (`GET /v1/tts/voices`):** the user wants two fixed ones. A closed list also saves a call.
- **Streaming over WebSocket:** it lowers the latency of the first word, but today the orchestrator returns the whole audio, as for Piper and ElevenLabs.
- **A monthly character counter in the database:** useful, but for now the estimate on the page and the log are enough. It can be added if use grows.
