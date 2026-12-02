/**
 * @file frontend/src/lib/nucleo/estimate.ts
 * @description The estimate of a long task as one line (Z4, ADR-054): what
 * its plan will cost and how long it will take, said as a rough figure.
 */
import type { Lang } from "@/lib/i18n";

import type { PlanEstimate } from "./runTypes";

const WORDS = {
    en: { head: "Estimate", about: "about", min: "min" },
    it: { head: "Stima", about: "circa", min: "min" },
} as const;

/** "Stima: circa 0,80 USD · circa 12 min". */
export function estimateLine(estimate: PlanEstimate, lang: Lang): string {
    const words = WORDS[lang];
    const cost = estimate.cost_usd.toLocaleString(lang === "it" ? "it-IT" : "en-US", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
    });
    const minutes = Math.max(1, Math.round(estimate.seconds / 60));
    return `${words.head}: ${words.about} ${cost} USD · ${words.about} ${minutes} ${words.min}`;
}
