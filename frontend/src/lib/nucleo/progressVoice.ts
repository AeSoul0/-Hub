/**
 * @file frontend/src/lib/nucleo/progressVoice.ts
 * @description What the Nucleo says while it works (Z2b), without a model:
 * at the start of a long command, at once; at each step of a plan, "step 2
 * of 4"; never more. The end is the answer itself, its spoken version.
 */
import { catalog, type Lang } from "@/lib/i18n";

import type { PlanStep } from "./runTypes";

const TEXT = catalog("progressVoice.TEXT", {
    en: {
        start: "Working on it.",
        step: (index: number, total: number, text: string) => `Step ${index} of ${total}: ${text}`,
    },
    it: {
        start: "Ci lavoro.",
        step: (index: number, total: number, text: string) => `Passo ${index} di ${total}: ${text}`,
    },
});

// A step is said by its start: the full text is in the runs pane.
const STEP_CHARS = 80;

/** Said when a command arrives: only a long one, a simple answer comes soon. */
export function startLine(guess: "simple" | "long", lang: Lang): string | null {
    return guess === "long" ? TEXT[lang].start : null;
}

/**
 * The step of a plan that just started, to say: the first one "doing" that
 * was not said yet (`said` is the index last said for this run, -1 for none).
 * A plan of one step is not worth a word.
 */
export function stepToSay(
    steps: PlanStep[],
    said: number,
    lang: Lang
): { index: number; line: string } | null {
    const index = steps.findIndex((step) => step.status === "doing");
    if (steps.length < 2 || index < 0 || index === said) {
        return null;
    }
    const text = steps[index].text.trim();
    const short = text.length > STEP_CHARS ? `${text.slice(0, STEP_CHARS - 1).trimEnd()}…` : text;
    const line = TEXT[lang].step(index + 1, steps.length, short);
    return { index, line: /[.!?…]$/.test(line) ? line : `${line}.` };
}
