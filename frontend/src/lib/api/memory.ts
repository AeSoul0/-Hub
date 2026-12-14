/**
 * @file frontend/src/lib/api/memory.ts
 * @description Memory and documents (F6, ADR-027): types of /api/memory and
 * /api/documents, the citations an answer carries, and the memory settings
 * the MEMORIA and DOCUMENTI pages write through PUT /api/settings.
 */

import type { Schemas } from "@/lib/api/types";
import type { Lang } from "@/lib/i18n";

export type MemoryKind = Schemas["MemoryKind"];
export type TrustFilter = "all" | "trusted" | "untrusted";

export type Memory = Schemas["Memory"];

export type MemoryStatus = Schemas["MemoryStatus"];

export type MemoryView = Schemas["MemoryView"];

export interface MemoryChanges {
    content?: string;
    kind?: MemoryKind;
    trusted?: boolean;
}

export type DocumentFileInfo = Schemas["DocumentFileInfo"];

export type DocumentsView = Schemas["DocumentsView"];

export type BrowseView = Schemas["BrowseView"];

export type BrowseEntry = Schemas["BrowseEntry"];

export type SyncReport = Schemas["SyncReport"];

export type DocumentHit = Schemas["DocumentHit"];

export type Passage = Schemas["Passage"];

/** AEHUB_MEMORY_ENABLED as the backend reads it: off only for 0/false/off/no. */
export function memoryOn(value: string | undefined): boolean {
    return !["0", "false", "off", "no"].includes((value ?? "on").trim().toLowerCase());
}

export type CitedPart = string | { citation: string; path: string; locator: string };

/** Split an answer into text and its citations [doc: path#L12-30] / [doc: path#p3]. */
export function splitCitations(text: string): CitedPart[] {
    const parts: CitedPart[] = [];
    const pattern = /\[doc:\s*([^\]#\n]+?)\s*#\s*(L\d+-\d+|p\d+)\s*\]/g;
    let last = 0;

    for (const match of text.matchAll(pattern)) {
        const at = match.index ?? 0;
        if (at > last) {
            parts.push(text.slice(last, at));
        }
        parts.push({ citation: match[0], path: match[1].trim(), locator: match[2] });
        last = at + match[0].length;
    }

    if (last < text.length) {
        parts.push(text.slice(last));
    }
    return parts;
}

/** "L12-30" → "righe 12-30", "p3" → "pagina 3". */
export function locatorLabel(locator: string, lang: Lang = "en"): string {
    if (locator.startsWith("p")) {
        return `${lang === "it" ? "pagina" : "page"} ${locator.slice(1)}`;
    }
    return `${lang === "it" ? "righe" : "lines"} ${locator.slice(1)}`;
}

export function formatSize(bytes: number): string {
    if (bytes < 1024) {
        return `${bytes} B`;
    }
    if (bytes < 1024 * 1024) {
        return `${(bytes / 1024).toFixed(1)} KB`;
    }
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
