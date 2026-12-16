"""
@file backend/app/voice/pipeline.py
@description Turn-based speech transcription and synthesis for the HTTP API.

    audio --transcribe--> text --run(input_channel="voice")--> reply --speak--> audio

The transcript is the user's instruction: the run starts from it like from a
typed task (InputGuardrail included), marked as voice, so every HIGH-risk
action it proposes waits for approval on screen (PolicyEngine).

Speaking is best effort: without the engine or on failure the written reply
still arrives, with no audio.
"""

from __future__ import annotations

import asyncio
import base64
import logging
from typing import Tuple

from app.voice.engines import VoiceUnavailable, speech_to_text, text_to_speech

logger = logging.getLogger(__name__)

MAX_AUDIO_BYTES = 10 * 1024 * 1024
TRANSCRIBE_TIMEOUT_SECONDS = 60.0
SPEAK_TIMEOUT_SECONDS = 30.0


class AudioTooLarge(ValueError):
    pass


async def transcribe_audio(audio: bytes) -> str:
    """
    The words in a recording; "" when nothing was said. Raises
    VoiceUnavailable when voice is off or its engine is missing.
    """
    if len(audio) > MAX_AUDIO_BYTES:
        raise AudioTooLarge(f"Recordings are limited to {MAX_AUDIO_BYTES // (1024 * 1024)} MB.")

    if not audio:
        return ""

    engine = speech_to_text()

    return await asyncio.wait_for(
        asyncio.to_thread(engine.transcribe, audio),
        timeout=TRANSCRIBE_TIMEOUT_SECONDS,
    )


async def speak(text: str, local: bool = False) -> Tuple[str, str]:
    """
    (base64 audio, MIME type) of the reply, or ("", "") when it cannot be spoken.
    local: Piper speaks even with a cloud voice chosen (a sentence of a reply
    too long for the cloud, N1).
    Links are never said (1.0.3): the conversation shows them, clickable.
    """
    from app.voice.links import without_links

    text = without_links(text)
    if not text.strip():
        return "", ""

    try:
        engine = text_to_speech()
        synthesize = (
            engine.fallback.synthesize
            if local and hasattr(engine, "fallback")
            else engine.synthesize
        )
        audio, mime = await asyncio.wait_for(
            asyncio.to_thread(synthesize, text),
            timeout=SPEAK_TIMEOUT_SECONDS,
        )
    except VoiceUnavailable:
        return "", ""
    except Exception as exc:  # noqa: BLE001 - speech is optional: the text answer stays
        logger.warning("Speech synthesis failed: %s", exc)
        return "", ""

    return base64.b64encode(audio).decode("ascii"), mime


async def preview_voice(text: str) -> Tuple[str, str]:
    """
    The chosen voice saying `text`, for the Settings preview. Unlike speak()
    errors are raised, and with a cloud voice chosen it is the cloud
    (ElevenLabs or SpaceXAI) itself, never the Piper fallback: the preview
    shows what is wrong.
    """
    engine = text_to_speech()
    synthesize = getattr(engine, "synthesize_cloud", engine.synthesize)

    audio, mime = await asyncio.wait_for(
        asyncio.to_thread(synthesize, text),
        timeout=SPEAK_TIMEOUT_SECONDS,
    )

    return base64.b64encode(audio).decode("ascii"), mime


__all__ = ["AudioTooLarge", "MAX_AUDIO_BYTES", "preview_voice", "speak", "transcribe_audio"]
