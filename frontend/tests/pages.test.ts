/**
 * @file frontend/tests/pages.test.ts
 * @description Every page of the app has at least one component test (Z2):
 * some test file imports it. A new page without a test fails here.
 */
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, sep } from "node:path";

import { describe, expect, it } from "vitest";

const ROOT = join(__dirname, "..");
const APP = join(ROOT, "src", "app");

function files(dir: string, keep: (name: string) => boolean): string[] {
    return readdirSync(dir).flatMap((name) => {
        const path = join(dir, name);
        return statSync(path).isDirectory() ? files(path, keep) : keep(name) ? [path] : [];
    });
}

describe("the pages", () => {
    it("each has a component test", () => {
        const pages = files(APP, (name) => name === "page.tsx").map((path) =>
            relative(join(ROOT, "src"), path)
                .replace(/\.tsx$/, "")
                .split(sep)
                .join("/")
        );
        const tests = files(__dirname, (name) => /\.test\.tsx?$/.test(name))
            .map((path) => readFileSync(path, "utf8"))
            .join("\n");
        expect(pages.length).toBeGreaterThan(12);
        const untested = pages.filter((page) => !tests.includes(`"@/${page}"`));
        expect(untested).toEqual([]);
    });
});
