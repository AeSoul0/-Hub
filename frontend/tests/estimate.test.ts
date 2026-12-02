/**
 * @file frontend/tests/estimate.test.ts
 * @description The estimate of a long task as one line (Z4, ADR-054).
 */
import { describe, expect, it } from "vitest";

import { estimateLine } from "@/lib/nucleo/estimate";

describe("estimateLine", () => {
    it("says cost and minutes as a rough figure, in the chosen language", () => {
        const estimate = { cost_usd: 0.8, seconds: 750, steps: 4 };
        expect(estimateLine(estimate, "it")).toBe("Stima: circa 0,80 USD · circa 13 min");
        expect(estimateLine(estimate, "en")).toBe("Estimate: about 0.80 USD · about 13 min");
    });

    it("never says less than one minute", () => {
        expect(estimateLine({ cost_usd: 0, seconds: 4, steps: 2 }, "it")).toBe(
            "Stima: circa 0,00 USD · circa 1 min"
        );
    });
});
