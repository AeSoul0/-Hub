/**
 * @file frontend/src/components/nucleo/useSpeech.ts
 * @description The voice of the Nucleo's answers: a whole reply played at
 * once, or (N1) the answer spoken sentence by sentence, the next one
 * synthesized while one plays. A newer answer stops the voice of the older
 * one. `level` is the loudness the sphere follows, set by the playback here
 * and by the microphone while it records.
 *
 * Z2b: `announce` says a short line of progress ("Ci lavoro.", "Passo 2 di
 * 4") only when nothing is being said: it never cuts an answer, and the
 * answer cuts it.
 *
 * Z6 (ADR-066): `interrupt` stops what is being said at once, the sentence
 * playing and the ones after it (the speaker talked over the answer).
 */
import { useCallback, useRef, useState } from "react";

import { postJson } from "@/lib/api/client";
import { playReply } from "@/lib/nucleo/audio";
import { speakInSentences, splitSentences, type SpokenPiece } from "@/lib/nucleo/voice";
import { reportFirstSound } from "@/lib/nucleo/voiceClock";

import { silence } from "./nucleoText";

export function useSpeech() {
    const [speaking, setSpeaking] = useState(false);
    const level = useRef<() => number>(silence);
    // A newer answer stops the voice of the older one.
    const voiceTurn = useRef(0);
    // Whether something is being said right now (the state lags a render).
    const busy = useRef(false);
    // Stops the sound playing now (Z6).
    const playing = useRef<AbortController | null>(null);

    const play = useCallback((audio: string) => {
        const controller = new AbortController();
        playing.current = controller;
        // The first word read back after a spoken command (Z6).
        reportFirstSound();
        return playReply(
            audio,
            (meter) => {
                level.current = meter;
            },
            controller.signal
        );
    }, []);

    const playAudio = useCallback(
        async (audioBase64: string) => {
            setSpeaking(true);
            busy.current = true;
            try {
                await play(audioBase64);
            } catch {
                // The written reply is already there.
            } finally {
                setSpeaking(false);
                busy.current = false;
            }
        },
        [play]
    );

    // The answer spoken sentence by sentence (N1): the first sound comes after
    // one sentence, not the whole reply.
    const speakText = useCallback(
        async (reply: string) => {
            const turn = ++voiceTurn.current;
            const pieces = splitSentences(reply);
            if (!pieces.length) {
                return;
            }
            setSpeaking(true);
            busy.current = true;
            try {
                await speakInSentences(
                    pieces,
                    (piece) =>
                        postJson<SpokenPiece>("/api/voice/speak", {
                            text: piece,
                            reply_chars: reply.length,
                        }).catch(() => null),
                    (audio) => play(audio).catch(() => undefined),
                    () => voiceTurn.current === turn
                );
            } finally {
                if (voiceTurn.current === turn) {
                    setSpeaking(false);
                    busy.current = false;
                }
            }
        },
        [play]
    );

    /** Stop what is being said now, and the sentences after it. */
    const interrupt = useCallback(() => {
        voiceTurn.current += 1;
        playing.current?.abort();
        playing.current = null;
        level.current = silence;
        setSpeaking(false);
        busy.current = false;
    }, []);

    /** A line of progress, said only when nothing else is being said. */
    const announce = useCallback(
        async (line: string) => {
            if (!busy.current) {
                await speakText(line);
            }
        },
        [speakText]
    );

    /** The loudness to follow now (the microphone's, or silence). */
    const setLevel = useCallback((meter: () => number) => {
        level.current = meter;
    }, []);

    return { speaking, level, setLevel, playAudio, speakText, announce, interrupt };
}
