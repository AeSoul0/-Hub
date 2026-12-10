/**
 * @file frontend/tests/exportSegments.test.ts
 * @description The static export's prefetch files, flattened back to the names the router asks for (Next 16 on Windows).
 */

import { mkdirSync, mkdtempSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { describe, expect, it } from "vitest";

import { flattenExportSegments } from "../scripts/flattenExportSegments.mjs";

function tree(root: string): string[] {
    const found: string[] = [];
    const walk = (folder: string) => {
        for (const entry of readdirSync(folder, { withFileTypes: true })) {
            const full = path.join(folder, entry.name);
            if (entry.isDirectory()) {
                walk(full);
            } else {
                found.push(path.relative(root, full).split(path.sep).join("/"));
            }
        }
    };
    walk(root);
    return found.sort();
}

describe("the static export's prefetch files", () => {
    it("are moved from the folders Windows made to the flat names the router asks for", async () => {
        const out = mkdtempSync(path.join(tmpdir(), "export-"));
        const page = path.join(out, "control-plane", "runs", "view");
        mkdirSync(path.join(page, "__next.control-plane", "runs", "view"), { recursive: true });
        writeFileSync(path.join(page, "__next.control-plane", "__PAGE__.txt"), "a");
        writeFileSync(path.join(page, "__next.control-plane", "runs", "view", "__PAGE__.txt"), "b");
        writeFileSync(path.join(page, "index.html"), "<html></html>");

        const written = await flattenExportSegments(out);

        expect(written).toHaveLength(2);
        expect(tree(out)).toEqual([
            "control-plane/runs/view/__next.control-plane.__PAGE__.txt",
            "control-plane/runs/view/__next.control-plane.runs.view.__PAGE__.txt",
            "control-plane/runs/view/index.html",
        ]);
        expect(
            readFileSync(path.join(page, "__next.control-plane.runs.view.__PAGE__.txt"), "utf8")
        ).toBe("b");
    });

    it("leaves a Linux export, already flat, as it is, and does nothing without one", async () => {
        const out = mkdtempSync(path.join(tmpdir(), "export-"));
        mkdirSync(path.join(out, "control-plane"));
        writeFileSync(path.join(out, "control-plane", "__next.control-plane.__PAGE__.txt"), "a");

        expect(await flattenExportSegments(out)).toEqual([]);
        expect(tree(out)).toEqual(["control-plane/__next.control-plane.__PAGE__.txt"]);
        expect(await flattenExportSegments(path.join(out, "missing"))).toEqual([]);
    });
});
