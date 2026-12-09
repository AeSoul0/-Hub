# ADR-024: Voice settings and optional ElevenLabs cloud voice (F3)

## Status
**Accepted** (2026-10-26, the third milestone of the frontend roadmap, F3)

## Context
ADR-021 made the voice local: faster-whisper to understand, Piper to speak, no audio leaving the computer. The model, the language and the voice were environment variables (`AEHUB_STT_MODEL`, `AEHUB_STT_LANGUAGE`, `AEHUB_TTS_VOICE`): changing them meant a restart, and the interface did not show them. Also:

- The user asked for **ElevenLabs** as a more natural voice, **optional**.
- The answer of a run asked by voice that stopped for an approval came back written only.

## Decision

### 1. Voice settings change from the Control Plane, with no restart
They are in the `voice` group of `/api/settings`, with the same mechanism as M12 (database, then environment, then default):

| Setting | Values |
|---|---|
| `AEHUB_STT_MODEL` | `tiny`, `base`, `small`, `medium`, `large-v3-turbo`, `large-v3` |
| `AEHUB_STT_LANGUAGE` | A language, or `auto` |
| `AEHUB_TTS_ENGINE` | `piper` or `elevenlabs` |
| `AEHUB_TTS_VOICE` | The Piper voice |
| `AEHUB_ELEVENLABS_VOICE`, `AEHUB_ELEVENLABS_MODEL` | ElevenLabs' voice and model |

Choices are checked against their list. Names that end up in a path or a URL are checked with a regular expression (no `../`, no `/`). The engine reads the settings again at every use: a changed model or voice applies from the next sentence, and the previous engine is let go.

### 2. ElevenLabs is an optional engine, off by default
- The `ELEVENLABS_API_KEY` key is kept in the system keyring like the others: from the desktop app with `PUT /api/desktop/secrets`, in Docker with `python scripts/aehub.py setup`. It is never read back.
- The answer's text goes to `api.elevenlabs.io` (`POST /v1/text-to-speech/{voice_id}`); an MP3 comes back.
- The default model is `eleven_flash_v2_5`, the fastest and cheapest, with Italian.

### 3. Piper speaks whenever the cloud cannot

```mermaid
flowchart TD
    A[Answer to say] --> E{Engine = elevenlabs?}
    E -- no --> P[Piper, on this computer]
    E -- yes --> K{Key and voice set?}
    K -- no --> P
    K -- yes --> L{Over 2,500 characters?}
    L -- yes --> P
    L -- no --> X[ElevenLabs]
    X -- "error or no answer" --> P
    X -- MP3 --> S[Played]
    P --> S
```

The cost is per character, and a long answer reads better locally. An answer is never left silent because of the cloud.

### 4. The microphone stays local with any engine
With ElevenLabs, the answer's text leaves the computer, never the speaker's audio. The interface says so beside the choice.

### 5. New management API `/api/voice`

| Route | What it does |
|---|---|
| `GET /api/voice` | The settings in use; whether the ElevenLabs key is there (never its value); the models already downloaded, with their size |
| `GET /api/voice/elevenlabs/voices` | The account's voices; ids filtered with the setting's regular expression |
| `POST /api/voice/speak` | Says a text of at most 5,000 characters. With `preview=true` (the Settings preview) it uses only ElevenLabs and reports the real error; without it, best effort, used by the Nucleo for the answer of a resumed run |

None of these routes receives audio or starts a run: voice input stays one path (`/api/orchestrator/listen` and the WebSocket, ADR-019 and ADR-021). The API surface test still forbids `/api/voice/stream`.

### 6. A run asked by voice answers by voice also after an approval
- The `run.resumed` event carries `input_channel`, read from the run's stored task.
- When it is `voice`, the Nucleo says the answer and the sphere follows the voice's level.

### 7. The Control Plane's VOICE page
It holds:
- the recognition model and language, with the download size and an indicative RAM;
- the engine, with the warning about the text that leaves the computer;
- the Piper voice (suggestions, or any name of the catalogue);
- for ElevenLabs: the key, the list of voices and the model;
- the preview;
- the downloaded models.

## Consequences
- With the default engine nothing changes: everything stays on the computer, as in ADR-021.
- With ElevenLabs the answers go through ElevenLabs' servers, under their retention rules (zero retention only on enterprise plans) and at a cost per character.
- The configuration check warns, without blocking, when ElevenLabs is chosen but the key or the voice is missing.
- `docs/coverage/frontend-coverage.md` starts with this milestone and tracks the interface's coverage up to 100% in F10.
