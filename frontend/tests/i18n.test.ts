/**
 * @file frontend/tests/i18n.test.ts
 * @description The interface is complete in both languages (Z2):
 * - every catalog has the same keys in English and Italian, and no empty text;
 * - the components show no words of their own outside a catalog, except the
 *   names that read the same in both languages (ÆHub, Docker, the settings'
 *   names, the commands to type).
 *
 * The scan reads JSX text and the attributes a person reads or hears
 * (aria-label, title, placeholder, alt, label); a string inside an
 * expression, such as {x ?? "text"}, looks like code to it and is not seen.
 */
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

import { describe, expect, it } from "vitest";

const SRC = join(__dirname, "..", "src");

function sources(dir: string, ext: RegExp): string[] {
    return readdirSync(dir).flatMap((name) => {
        const path = join(dir, name);
        return statSync(path).isDirectory() ? sources(path, ext) : ext.test(name) ? [path] : [];
    });
}

// Words that are the same in English and Italian: names and technical terms.
const SAME_IN_BOTH = new Set([
    "ÆHub",
    "NUCLEO",
    "CONTROL PLANE",
    "Control Plane",
    "Run",
    "Docker",
    "Python",
    "Database",
    "RAM",
    "Embedding",
    "auto",
    "ok",
    "host=token",
    "tool, checker.rejected…",
]);

function sameInBoth(text: string): boolean {
    return (
        SAME_IN_BOTH.has(text.replace(/[\s·:,]+$/u, "")) ||
        /^[A-Z][A-Z0-9_]+$/.test(text) || // a setting's name
        /^python scripts\//.test(text) || // a command to type
        /^(https?|mqtt):\/\//.test(text) // an example address
    );
}

/** The code without comments, with the line breaks kept. */
function code(text: string): string {
    const blank = (part: string) => part.replace(/[^\n]/g, " ");
    return text
        .replace(/\/\*[\s\S]*?\*\//g, blank)
        .replace(/(^|\s)\/\/[^\n]*/g, "$1")
        .replace(/`(?:[^`\\]|\\.)*`/g, (template) => "`" + blank(template.slice(1, -1)) + "`");
}

/** The words a component shows that do not come from a catalog. */
function ownWords(source: string): string[] {
    const found: string[] = [];
    for (const line of code(source).split("\n")) {
        // Text between two tags or a tag and an expression: <p>Text</p>, <p>Text {x}</p>, {x} text</p>.
        for (const match of line.matchAll(
            /(?<![=-])>([^<>{}]*\p{L}{2,}[^<>{}]*)[<{]|\}([^<>{}]*\p{L}{2,}[^<>{}]*)<\//gu
        )) {
            const text = (match[1] ?? match[2]).trim();
            if (!/[()";=&|]|^as |^[?:]/.test(text)) {
                found.push(text);
            }
        }
        // Attributes a person reads or hears.
        for (const match of line.matchAll(
            /\b(?:aria-label|title|placeholder|alt|label)="([^"]*\p{L}{2,}[^"]*)"/gu
        )) {
            found.push(match[1].trim());
        }
        // A line of JSX that is only words.
        const bare = line.trim();
        if (
            /^\p{L}[\p{L}\d ,.'’-]*[\p{L}.!?…:]$/u.test(bare) &&
            bare.includes(" ") &&
            !/^(import|export|return|const|let|if|else|type|interface|case|default|function|from|catch|finally|await|throw|new|typeof)\b/.test(
                bare
            )
        ) {
            found.push(bare);
        }
    }
    return found.filter((text) => text && !sameInBoth(text));
}

describe("ownWords", () => {
    it("finds words outside the catalogs and lets code and names through", () => {
        expect(ownWords("<p>Loading the page</p>")).toEqual(["Loading the page"]);
        expect(ownWords("<p>Critic: {feedback}</p>")).toEqual(["Critic:"]);
        expect(ownWords('<input placeholder="Search here" />')).toEqual(["Search here"]);
        expect(ownWords("    Wait a moment\n")).toEqual(["Wait a moment"]);
        expect(ownWords("<p>{t.loading}</p>")).toEqual([]);
        expect(ownWords("<code>AEHUB_ALLOWED_DIRS</code>")).toEqual([]);
        expect(ownWords("<span>Docker</span>")).toEqual([]);
        expect(ownWords("const f = (): Promise<void> => {};")).toEqual([]);
        expect(ownWords("if (a >= 0.1 && max < 2) {}")).toEqual([]);
        expect(ownWords("// a comment, not text\n/* nor this */")).toEqual([]);
    });
});

describe("the interface in both languages", () => {
    it("shows no words of its own outside a catalog", () => {
        const found = sources(SRC, /\.tsx$/)
            .filter((path) => !path.endsWith(join("lib", "i18n.tsx")))
            .flatMap((path) =>
                ownWords(readFileSync(path, "utf8")).map(
                    (text) => `${relative(SRC, path)}: ${text}`
                )
            );
        expect(found).toEqual([]);
    });

    const modules = import.meta.glob<Record<string, unknown>>("/src/**/*.{ts,tsx}");
    const withCatalogs = Object.keys(modules).filter((path) =>
        /\bcatalog\(/.test(readFileSync(join(SRC, "..", path), "utf8"))
    );

    it("finds the catalogs", () => {
        expect(withCatalogs.length).toBeGreaterThan(30);
    });

    /** Where the two entries differ: a missing key or an empty text. */
    function differences(en: unknown, it: unknown, at: string): string[] {
        if (typeof en === "string" || typeof it === "string") {
            if (typeof en !== typeof it) return [`${at}: a text in one language only`];
            return (en as string).trim() && (it as string).trim() ? [] : [`${at}: empty`];
        }
        if (typeof en === "function" || typeof it === "function") {
            return typeof en === typeof it ? [] : [`${at}: a function in one language only`];
        }
        if (en && it && typeof en === "object" && typeof it === "object") {
            const keys = new Set([...Object.keys(en), ...Object.keys(it)]);
            return [...keys].flatMap((key) => {
                if (!(key in en)) return [`${at}.${key}: missing in English`];
                if (!(key in it)) return [`${at}.${key}: missing in Italian`];
                return differences(
                    (en as Record<string, unknown>)[key],
                    (it as Record<string, unknown>)[key],
                    `${at}.${key}`
                );
            });
        }
        return en === it ? [] : [`${at}: ${String(en)} / ${String(it)}`];
    }

    it("has every catalog complete in English and Italian", async () => {
        const problems: string[] = [];
        let catalogs = 0;
        for (const path of withCatalogs) {
            const exported = await modules[path]();
            for (const [name, value] of Object.entries(exported)) {
                if (
                    value &&
                    typeof value === "object" &&
                    Object.keys(value).sort().join() === "en,it"
                ) {
                    catalogs += 1;
                    const { en, it } = value as { en: unknown; it: unknown };
                    problems.push(...differences(en, it, `${path} ${name}`));
                }
            }
        }
        expect(catalogs).toBeGreaterThan(15);
        expect(problems).toEqual([]);
    });
});
