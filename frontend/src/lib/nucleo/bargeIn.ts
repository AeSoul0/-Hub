/**
 * @file frontend/src/lib/nucleo/bargeIn.ts
 * @description Interrupting the voice (Z6, ADR-066): while an answer is
 * read aloud, the microphone listens with the browser's echo cancellation,
 * and speaking over the answer stops it, then the Nucleo listens.
 *
 * Nothing is recorded or sent here: only the level is read, in the page.
 * The answer's own sound must not stop it, so speech counts only when it is
 * louder than the residual echo (a share of the playback level) and lasts:
 * a cough or a click is too short.
 */

import { levelMeter } from "./audio";

export interface BargeInRules {
    /** Level (0..1, as the microphone meter) that may be speech. */
    speechLevel: number;
    /** Above the playback level times this: louder than the echo it leaves. */
    echoRatio: number;
    /** Speech for this long, in total, stops the answer. */
    speechMs: number;
    /** A pause longer than this starts the count again. */
    gapMs: number;
    /** The start of the answer is ignored (the echo canceller adapts). */
    settleMs: number;
}

export const BARGE_IN: BargeInRules = {
    speechLevel: 0.18,
    echoRatio: 0.6,
    speechMs: 350,
    gapMs: 250,
    settleMs: 400,
};

/**
 * Whether the speaker is talking over the answer, from the microphone and
 * playback levels over time. Call `update(mic, playback, now)` every ~50 ms.
 */
export class BargeInWatch {
    private spoken = 0;
    private lastLoud = -Infinity;
    private readonly started: number;

    constructor(
        now: number,
        private readonly rules: BargeInRules = BARGE_IN
    ) {
        this.started = now;
    }

    update(mic: number, playback: number, now: number): boolean {
        if (now - this.started < this.rules.settleMs) {
            return false;
        }
        const loud = mic >= this.rules.speechLevel && mic >= playback * this.rules.echoRatio;
        if (!loud) {
            if (now - this.lastLoud > this.rules.gapMs) {
                this.spoken = 0;
            }
            return false;
        }
        // Speech is the time between loud readings close enough together.
        this.spoken =
            now - this.lastLoud <= this.rules.gapMs ? this.spoken + now - this.lastLoud : 0;
        this.lastLoud = now;
        return this.spoken >= this.rules.speechMs;
    }
}

export interface BargeInListener {
    stop(): void;
}

const POLL_MS = 50;

/**
 * Open the microphone (echo cancellation on) and call `onSpeech` once when
 * the speaker talks over the answer. `playback` reads the answer's level.
 */
export async function listenForBargeIn(
    playback: () => number,
    onSpeech: () => void,
    rules: BargeInRules = BARGE_IN
): Promise<BargeInListener> {
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
        return { stop: () => undefined };
    }
    const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: false },
    });
    const context = new AudioContext();
    const analyser = context.createAnalyser();
    analyser.fftSize = 1024;
    context.createMediaStreamSource(stream).connect(analyser);
    const mic = levelMeter(analyser);
    const watch = new BargeInWatch(Date.now(), rules);

    let stopped = false;
    const stop = () => {
        if (stopped) {
            return;
        }
        stopped = true;
        clearInterval(timer);
        stream.getTracks().forEach((track) => track.stop());
        void context.close();
    };
    const timer = setInterval(() => {
        if (watch.update(mic(), playback(), Date.now())) {
            stop();
            onSpeech();
        }
    }, POLL_MS);
    return { stop };
}
