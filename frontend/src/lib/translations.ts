/**
 * @file frontend/src/lib/translations.ts
 * @description The languages after English and Italian (ADR-080): their
 * text is not written by hand next to the code, but generated from the
 * English one by `scripts/translate.py --lang xx` into
 * `src/locales/xx.json`, one flat catalog per language.
 *
 * - English is the source. Every catalog registers its English text under an
 *   area name (`catalog("nucleo.TEXT", {...})`), and the test
 *   `tests/translations.test.ts` writes it flat to `src/locales/en.json`:
 *   "nucleo.TEXT.draft" -> "draft".
 * - A text made by a function (`(minutes) => \`${minutes} min\``) is stored
 *   as a template with numbered placeholders: "{0} min". A translation
 *   keeps the same placeholders.
 * - A text with no translation, or one the function cannot be made into a
 *   template for, stays English.
 */

/** A generated catalog: "area.key" -> text, with {0}, {1}... for the arguments. */
export type Table = Record<string, string>;

const PLACEHOLDER = /\{(\d+)\}/g;

/** The placeholders of a text, sorted: "{1} of {0}" -> ["{0}", "{1}"]. */
export function placeholders(text: string): string[] {
    return [...new Set(text.match(PLACEHOLDER) ?? [])].sort();
}

/** A template with its arguments in place. */
export function fill(template: string, args: unknown[]): string {
    return template.replace(PLACEHOLDER, (whole, index: string) =>
        Number(index) < args.length ? String(args[Number(index)]) : whole
    );
}

/**
 * The template of a text made by a function: the function called with
 * "{0}", "{1}"... in place of its arguments. Null when it cannot be: it
 * fails with text arguments (it does arithmetic on a number), returns
 * something else than text, or leaves an argument out.
 */
export function templateOf(make: (...args: never[]) => unknown): string | null {
    const marks = Array.from({ length: make.length }, (_, index) => `{${index}}`);
    return byText(make, marks) ?? byNumber(make, marks);
}

function byText(make: (...args: never[]) => unknown, marks: string[]): string | null {
    try {
        const text = (make as (...args: string[]) => unknown)(...marks);
        return typeof text === "string" && marks.every((mark) => text.includes(mark)) ? text : null;
    } catch {
        return null;
    }
}

/**
 * A function of numbers: called with numbers no text has (7000001...), each
 * put back as its placeholder. A number it formats (decimals, thousands)
 * makes no template. A plural picks the form for many ("{0} minutes").
 */
function byNumber(make: (...args: never[]) => unknown, marks: string[]): string | null {
    const numbers = marks.map((_, index) => 7000001 + index);
    try {
        const made = (make as (...args: number[]) => unknown)(...numbers);
        if (typeof made !== "string") {
            return null;
        }
        let text = made;
        for (const [index, number] of numbers.entries()) {
            const written = String(number);
            if (
                !text.includes(written) ||
                new RegExp(`${written}[.,]\\d|\\d${written}|${written}\\d`).test(text)
            ) {
                return null;
            }
            text = text.split(written).join(marks[index]);
        }
        return text;
    } catch {
        return null;
    }
}

/**
 * Every text of a catalog's English entry, flat: "area.key.sub" -> text or
 * template. Functions that make no template are left out: they stay English.
 */
export function flatten(area: string, english: unknown, into: Table = {}): Table {
    if (typeof english === "string") {
        into[area] = english;
    } else if (typeof english === "function") {
        const template = templateOf(english as (...args: never[]) => unknown);
        if (template !== null) {
            into[area] = template;
        }
    } else if (english && typeof english === "object") {
        for (const [key, value] of Object.entries(english)) {
            flatten(`${area}.${key}`, value, into);
        }
    }
    return into;
}

/** The English entry with every text the table has, in its language. */
export function translate<T>(area: string, english: T, table: Table): T {
    if (typeof english === "string") {
        return (table[area] ?? english) as T;
    }
    if (typeof english === "function") {
        const template = table[area];
        if (template === undefined) {
            return english;
        }
        return ((...args: unknown[]) => fill(template, args)) as T;
    }
    if (english && typeof english === "object" && !Array.isArray(english)) {
        return Object.fromEntries(
            Object.entries(english).map(([key, value]) => [
                key,
                translate(`${area}.${key}`, value, table),
            ])
        ) as T;
    }
    return english;
}
