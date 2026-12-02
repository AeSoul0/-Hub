/**
 * @file frontend/src/lib/nucleo/voiceClock.ts
 * @description The time of the voice (Z6, ADR-066): from the end of a spoken
 * command (the recording stops) to the first word read back (the first
 * sound of the answer). Each measure goes to the backend, which keeps it
 * with the command timings for SISTEMA (POST /api/system/timings/voice).
 */
import { postJson } from "@/lib/api/client";

// A spoken command whose answer has not started after this long is not
// measured: the answer came by text, or the voice was off.
const FORGET_MS = 120_000;

let endedAt: number | null = null;

/** The recording of a spoken command ended now. */
export function markSpeechEnd(now: number = performance.now()): void {
    endedAt = now;
}

/** The first sound of an answer: the seconds since the spoken command ended, once. */
export function firstSound(now: number = performance.now()): number | null {
    if (endedAt === null) {
        return null;
    }
    const elapsed = now - endedAt;
    endedAt = null;
    return elapsed > 0 && elapsed <= FORGET_MS ? elapsed / 1000 : null;
}

/** Send the measure, if there is one; never in the way of the answer. */
export function reportFirstSound(now: number = performance.now()): void {
    const seconds = firstSound(now);
    if (seconds !== null) {
        void postJson("/api/system/timings/voice", { seconds }).catch(() => undefined);
    }
}
