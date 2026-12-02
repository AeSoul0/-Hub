/**
 * @file frontend/tests/time.test.ts
 * @description Z4: a time from the backend is UTC whether it carries "Z",
 * "+00:00" or, from an older backend, no zone at all.
 */
import { describe, expect, it } from "vitest";

import { parseTime, timeOf } from "@/lib/time";

describe("parseTime", () => {
    const utc = Date.UTC(2026, 11, 2, 10, 30, 0);

    it("reads the offset the backend writes now", () => {
        expect(parseTime("2026-12-02T10:30:00+00:00")).toBe(utc);
        expect(parseTime("2026-12-02T11:30:00+01:00")).toBe(utc);
    });

    it("reads Z and a time without zone as UTC", () => {
        expect(parseTime("2026-12-02T10:30:00Z")).toBe(utc);
        expect(parseTime("2026-12-02T10:30:00")).toBe(utc);
        expect(parseTime("2026-12-02T10:30:00.250000")).toBe(utc + 250);
    });

    it("says when a text is not a time", () => {
        expect(parseTime("not a time")).toBeNaN();
        expect(Number.isNaN(timeOf("").getTime())).toBe(true);
    });
});
