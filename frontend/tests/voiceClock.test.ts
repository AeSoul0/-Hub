/**
 * @file frontend/tests/voiceClock.test.ts
 * @description Z6 (ADR-066): the time of the voice is measured once per
 * spoken command, from the end of the recording to the first sound.
 */
import { describe, expect, it } from "vitest";

import { firstSound, markSpeechEnd } from "@/lib/nucleo/voiceClock";

describe("the clock of the voice", () => {
    it("measures from the end of the sentence to the first sound, once", () => {
        markSpeechEnd(1000);
        expect(firstSound(2800)).toBeCloseTo(1.8);
        // The next sentence of the same answer is not a new measure.
        expect(firstSound(4000)).toBeNull();
    });

    it("measures nothing without a spoken command, or after too long", () => {
        expect(firstSound(5000)).toBeNull();
        markSpeechEnd(0);
        expect(firstSound(200_000)).toBeNull();
    });
});
