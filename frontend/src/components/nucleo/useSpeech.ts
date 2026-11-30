/**
 * @file frontend/src/components/nucleo/useSpeech.ts
 * @description The voice of the Nucleo's answers: a whole reply played at
 * once, or (N1) the answer spoken sentence by sentence, the next one
 * synthesized while one plays. A newer answer stops the voice of the older
 * one. `level` is the loudness the sphere follows, set by the playback here
 * and by the microphone while it records.
 */
import { useCallback, useRef, useState } from "react";

import { postJson } from "@/lib/api/client";
import { playReply } from "@/lib/nucleo/audio";
import { speakInSentences, splitSentences, type SpokenPiece } from "@/lib/nucleo/voice";

import { silence } from "./nucleoText";

export function useSpeech() {
    const [speaking, setSpeaking] = useState(false);
    const level = useRef<() => number>(silence);
    // A newer answer stops the voice of the older one.
    const voiceTurn = useRef(0);

    const playAudio = useCallback(async (audioBase64: string) => {
        setSpeaking(true);
        try {
            await playReply(audioBase64, (meter) => {
                level.current = meter;
            });
        } catch {
            // The written reply is already there.
        } finally {
            setSpeaking(false);
        }
    }, []);

    // The answer spoken sentence by sentence (N1): the first sound comes after
    // one sentence, not the whole reply.
    const speakText = useCallback(async (reply: string) => {
        const turn = ++voiceTurn.current;
        const pieces = splitSentences(reply);
        if (!pieces.length) {
            return;
        }
        setSpeaking(true);
        try {
            await speakInSentences(
                pieces,
                (piece) =>
                    postJson<SpokenPiece>("/api/voice/speak", {
                        text: piece,
                        reply_chars: reply.length,
                    }).catch(() => null),
                (audio) =>
                    playReply(audio, (meter) => {
                        level.current = meter;
                    }).catch(() => undefined),
                () => voiceTurn.current === turn
            );
        } finally {
            if (voiceTurn.current === turn) {
                setSpeaking(false);
            }
        }
    }, []);

    /** The loudness to follow now (the microphone's, or silence). */
    const setLevel = useCallback((meter: () => number) => {
        level.current = meter;
    }, []);

    return { speaking, level, setLevel, playAudio, speakText };
}
