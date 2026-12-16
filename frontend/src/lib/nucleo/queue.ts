/**
 * @file frontend/src/lib/nucleo/queue.ts
 * @description The queue of messages written while Aurora works (roadmap
 * point 5): what each one says and carries, and whether the queue is paused.
 *
 * The queue is kept in this browser's IndexedDB, attached files included,
 * so a reload, a closed window or a restart of ÆHub loses nothing. A queue
 * found at start is paused: nothing is sent until the owner says so. Where
 * IndexedDB cannot be opened (a private window that refuses it), the queue
 * lives in this page only.
 *
 * How a message goes while Aurora works (`dispatchMode`) is adapted from T3
 * Code (MIT, Copyright (c) 2026 T3 Tools Inc.),
 * packages/client-runtime/src/state/composerDispatch.ts: the default from the
 * settings, the other one with the alternate key, and a queue whenever
 * steering cannot take the message (attachments go with a message of their
 * own, never into an answer being written).
 */
import { attachmentName, type CommandAttachment } from "@/lib/nucleo/attachments";

export interface QueuedMessage {
    id: string;
    text: string;
    attachments: CommandAttachment[];
}

/** What a message written while Aurora works does (AEHUB_BUSY_MESSAGES). */
export type BusyMode = "queue" | "steer" | "parallel";

/** "now": no answer is being written, the message goes as usual. */
export function dispatchMode(input: {
    running: boolean;
    preferred: BusyMode;
    alternate: boolean;
    hasAttachments: boolean;
}): BusyMode | "now" {
    if (!input.running) return "now";
    const mode = input.alternate
        ? input.preferred === "steer"
            ? "queue"
            : "steer"
        : input.preferred;
    return mode === "steer" && input.hasAttachments ? "queue" : mode;
}

export interface QueueState {
    items: QueuedMessage[];
    paused: boolean;
}

const DATABASE = "aehub-nucleo";
const STORE = "queue";
const KEY = "state";

let memory: QueueState = { items: [], paused: false };

function open(): Promise<IDBDatabase | null> {
    if (typeof indexedDB === "undefined") return Promise.resolve(null);
    return new Promise((resolve) => {
        try {
            const request = indexedDB.open(DATABASE, 1);
            request.onupgradeneeded = () => request.result.createObjectStore(STORE);
            request.onsuccess = () => resolve(request.result);
            request.onerror = () => resolve(null);
            request.onblocked = () => resolve(null);
        } catch {
            resolve(null);
        }
    });
}

/** The queue as it was left; paused when it holds anything (point 5). */
export async function loadQueue(): Promise<QueueState> {
    const database = await open();
    let found: QueueState = memory;
    if (database) {
        found = await new Promise<QueueState>((resolve) => {
            try {
                const request = database.transaction(STORE).objectStore(STORE).get(KEY);
                request.onsuccess = () => resolve((request.result as QueueState) ?? memory);
                request.onerror = () => resolve(memory);
            } catch {
                resolve(memory);
            }
        });
        database.close();
    }
    const items = Array.isArray(found.items) ? found.items : [];
    return { items, paused: items.length > 0 };
}

/** Keep the queue; it is only lost when the browser cannot store at all. */
export async function saveQueue(state: QueueState): Promise<void> {
    memory = state;
    const database = await open();
    if (!database) return;
    await new Promise<void>((resolve) => {
        try {
            const transaction = database.transaction(STORE, "readwrite");
            transaction.objectStore(STORE).put(state, KEY);
            transaction.oncomplete = () => resolve();
            transaction.onerror = () => resolve();
            transaction.onabort = () => resolve();
        } catch {
            resolve();
        }
    });
    database.close();
}

/** Move one message up (-1) or down (+1); the queue unchanged at its ends. */
export function moved(items: QueuedMessage[], id: string, step: -1 | 1): QueuedMessage[] {
    const from = items.findIndex((item) => item.id === id);
    const to = from + step;
    if (from < 0 || to < 0 || to >= items.length) return items;
    const next = [...items];
    [next[from], next[to]] = [next[to], next[from]];
    return next;
}

function sameAttachment(a: CommandAttachment, b: CommandAttachment): boolean {
    if (a instanceof File || b instanceof File) return a === b;
    return a.path === b.path;
}

/** The whole queue as one message: texts in order, attachments without duplicates. */
export function merged(items: QueuedMessage[]): Omit<QueuedMessage, "id"> {
    const attachments: CommandAttachment[] = [];
    for (const item of items) {
        for (const file of item.attachments) {
            if (!attachments.some((seen) => sameAttachment(seen, file))) attachments.push(file);
        }
    }
    return {
        text: items
            .map((item) => item.text.trim())
            .filter(Boolean)
            .join("\n\n"),
        attachments,
    };
}

/** The names of a message's attachments, for its line in the queue. */
export function attachmentNames(item: QueuedMessage): string {
    return item.attachments.map(attachmentName).join(", ");
}

/** Forget the page's copy (tests). */
export function resetQueueMemory(): void {
    memory = { items: [], paused: false };
}
