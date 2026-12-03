/**
 * @file frontend/tests/translations.test.ts
 * @description ADR-080: the English source of the translations, and the
 * check of every generated language.
 *
 * - `src/locales/en.json` is every English text of the interface, flat, as
 *   `scripts/translate.py` reads it. It must match the code:
 *   `AEHUB_WRITE_LOCALES=1 npx vitest run tests/translations.test.ts`
 *   writes it again after a text changed.
 * - Every generated catalog (`src/locales/xx.json`) has every English text,
 *   translated from the English of today (`xx.sources.json`), with the same
 *   {0}, {1}... placeholders, and nothing else.
 */
import fs from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { catalog, ENGLISH, LANGS } from "@/lib/i18n";
import { fill, flatten, placeholders, templateOf, translate, type Table } from "@/lib/translations";

const SRC = path.resolve(__dirname, "../src");
const LOCALES = path.join(SRC, "locales");

// Every module, so every catalog registers its English text.
import.meta.glob("../src/**/*.{ts,tsx}", { eager: true });

function english(): Table {
    const table: Table = {};
    for (const [area, texts] of [...ENGLISH.entries()].sort(([a], [b]) => a.localeCompare(b))) {
        if (!area.startsWith("test.")) {
            flatten(area, texts, table);
        }
    }
    return table;
}

function read(file: string): Table {
    return JSON.parse(fs.readFileSync(path.join(LOCALES, file), "utf-8")) as Table;
}

function generatedLanguages(): string[] {
    return fs
        .readdirSync(LOCALES)
        .filter((file) => /^[a-z]{2,3}\.json$/.test(file) && file !== "en.json")
        .map((file) => file.replace(".json", ""));
}

describe("the English source", () => {
    it("is written out as the code says it", () => {
        const table = english();
        const text = `${JSON.stringify(table, null, 2)}\n`;
        if (process.env.AEHUB_WRITE_LOCALES === "1") {
            fs.writeFileSync(path.join(LOCALES, "en.json"), text);
        }
        expect(Object.keys(table).length).toBeGreaterThan(1000);
        expect(
            fs.readFileSync(path.join(LOCALES, "en.json"), "utf-8"),
            "src/locales/en.json is out of date: AEHUB_WRITE_LOCALES=1 npx vitest run tests/translations.test.ts"
        ).toBe(text);
    });

    it("names every catalog once", () => {
        const areas: string[] = [];
        const files = fs.readdirSync(SRC, { recursive: true }) as string[];
        for (const file of files.filter((name) => /\.tsx?$/.test(name))) {
            const source = fs.readFileSync(path.join(SRC, file), "utf-8");
            for (const match of source.matchAll(/[cC]atalog(?:<[^(]*>)?\(\s*"([^"]+)"/g)) {
                areas.push(match[1]);
            }
        }
        expect(areas.length).toBeGreaterThan(70);
        expect(areas.filter((area, index) => areas.indexOf(area) !== index)).toEqual([]);
    });
});

describe("every generated language", () => {
    const source = english();

    it("has its catalog for every language of LANGS but English and Italian", () => {
        const offered = LANGS.map((entry) => entry.value as string).filter(
            (lang) => lang !== "en" && lang !== "it"
        );
        expect(generatedLanguages().sort()).toEqual(expect.arrayContaining(offered.sort()));
        for (const lang of offered) {
            expect(fs.existsSync(path.join(LOCALES, `${lang}.sources.json`))).toBe(true);
        }
    });

    for (const lang of generatedLanguages()) {
        it(`${lang}: complete, current, with the same placeholders`, () => {
            const table = read(`${lang}.json`);
            const from = read(`${lang}.sources.json`);
            const missing = Object.keys(source).filter((key) => !(key in table));
            const stale = Object.keys(source).filter(
                (key) => key in table && from[key] !== source[key]
            );
            const unknown = Object.keys(table).filter((key) => !(key in source));
            const broken = Object.keys(table).filter(
                (key) =>
                    key in source &&
                    placeholders(table[key]).join() !== placeholders(source[key]).join()
            );
            const run = `python scripts/translate.py --lang ${lang}`;
            expect(missing, `${missing.length} texts without translation: ${run}`).toEqual([]);
            expect(stale, `${stale.length} texts changed in English: ${run}`).toEqual([]);
            expect(unknown, "texts that are no longer in English").toEqual([]);
            expect(broken, "placeholders that differ from English").toEqual([]);
        });

        it(`${lang}: offered in LANGS`, () => {
            expect(LANGS.map((entry) => entry.value as string)).toContain(lang);
        });
    }
});

describe("a generated language at work", () => {
    it("makes templates of the functions that can be", () => {
        expect(templateOf((minutes: string) => `Expires in ${minutes} min`)).toBe(
            "Expires in {0} min"
        );
        expect(templateOf((a: string, b: string) => `${b} of ${a}`)).toBe("{1} of {0}");
        // Arithmetic on a number, or an argument left out: stays English.
        expect(templateOf((n: number) => `${n.toFixed(1)} s`)).toBeNull();
        expect(templateOf((n: string) => (n ? "some" : "none"))).toBeNull();
        expect(fill("{1} of {0}", [3, 5])).toBe("5 of 3");
        expect(placeholders("{1} di {0} e {0}")).toEqual(["{0}", "{1}"]);
    });

    it("translates what the table has and keeps English for the rest", () => {
        const english = {
            title: "Settings",
            save: (label: string) => `Save ${label}`,
            nested: { on: "on", off: "off" },
            seconds: (n: number) => `${n.toFixed(1)} s`,
        };
        const french = translate("test.area", english, {
            "test.area.title": "Réglages",
            "test.area.save": "Enregistrer {0}",
            "test.area.nested.on": "activé",
        });
        expect(french.title).toBe("Réglages");
        expect(french.save("la clé")).toBe("Enregistrer la clé");
        expect(french.nested).toEqual({ on: "activé", off: "off" });
        expect(french.seconds(1.25)).toBe("1.3 s");
    });

    it("builds a language of LANGS from the generated table, once", () => {
        const texts = catalog("test.LANGS", { en: { hello: "Hello" }, it: { hello: "Ciao" } });
        expect(texts.en.hello).toBe("Hello");
        expect(texts.it.hello).toBe("Ciao");
        expect(flatten("test.LANGS", texts.en)).toEqual({ "test.LANGS.hello": "Hello" });
    });
});
