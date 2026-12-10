/**
 * @file frontend/scripts/flattenExportSegments.mjs
 * @description After `next build` with the static export: put the router's prefetch files where the router asks for them.
 *
 * The client router asks for each page's segments as flat files next to the
 * page, such as `control-plane/__next.control-plane.__PAGE__.txt`. Next 16
 * builds those names from paths taken with `path.relative`, so on Windows
 * they hold backslashes, and `path.join` turns them into folders:
 * `control-plane/__next.control-plane/__PAGE__.txt`. The server then answers
 * 404, and in the Windows app every page change loads the whole page again.
 * Found by the desktop experience suite on the Windows runner.
 *
 * This moves every file under a `__next.*` folder back to the flat name the
 * router uses, and removes the folder. Elsewhere there are no such folders,
 * and nothing changes. Run by `npm run build`; it does nothing without `out/`.
 *
 *     node scripts/flattenExportSegments.mjs [out]
 */

import { existsSync, promises as fs } from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const PREFIX = "__next.";

/** @param {string} folder @returns {Promise<string[]>} */
async function filesUnder(folder) {
    /** @type {string[]} */
    const found = [];
    for (const entry of await fs.readdir(folder, { withFileTypes: true })) {
        const full = path.join(folder, entry.name);
        if (entry.isDirectory()) {
            found.push(...(await filesUnder(full)));
        } else {
            found.push(full);
        }
    }
    return found;
}

/**
 * Flatten every `__next.*` folder under `root` into files beside it; the files it wrote.
 * @param {string} root
 * @returns {Promise<string[]>}
 */
export async function flattenExportSegments(root) {
    /** @type {string[]} */
    const written = [];

    /** @param {string} folder */
    async function walk(folder) {
        for (const entry of await fs.readdir(folder, { withFileTypes: true })) {
            if (!entry.isDirectory()) {
                continue;
            }
            const full = path.join(folder, entry.name);
            if (!entry.name.startsWith(PREFIX)) {
                await walk(full);
                continue;
            }
            for (const file of await filesUnder(full)) {
                const rest = path.relative(full, file).split(path.sep).join(".");
                const target = path.join(folder, `${entry.name}.${rest}`);
                await fs.rename(file, target);
                written.push(target);
            }
            await fs.rm(full, { recursive: true, force: true });
        }
    }

    if (existsSync(root)) {
        await walk(root);
    }
    return written;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
    const root = process.argv[2] ?? "out";
    const written = await flattenExportSegments(root);
    if (written.length > 0) {
        console.log(`Flattened ${written.length} prefetch files in ${root}.`);
    }
}
