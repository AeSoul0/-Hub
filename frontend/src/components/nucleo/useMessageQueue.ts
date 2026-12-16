/**
 * @file frontend/src/components/nucleo/useMessageQueue.ts
 * @description Messages written while Aurora works (roadmap point 5).
 *
 * With AEHUB_BUSY_MESSAGES (SETTINGS → Interface):
 * - queue (default): the message waits in a queue, attachments included.
 *   The queue can be edited, reordered, emptied, sent all at once as one
 *   message, or one of its messages sent at once as a note. Each message
 *   goes when the previous answer has ended;
 * - steer: the message reaches the answer being written
 *   (POST /api/orchestrator/steer), which reads it at its next step. A
 *   message with attachments, or one that comes when the answer has just
 *   ended, goes in the queue instead. Notes the answer never read come back
 *   (answer.steer_unread) and go as the next message;
 * - parallel: every message starts its own answer at once, as before.
 *
 * Alt+Enter sends with the other of queue and steer (as T3 Code's alternate
 * send). The queue stops (paused) when an answer is stopped or fails, when
 * ÆHub restarts, and when the page opens on a queue left from before: what
 * is in it is never lost, and it goes on with Resume.
 */
import { useCallback, useEffect, useRef, useState } from "react";

import { postJson } from "@/lib/api/client";
import type { Schemas } from "@/lib/api/types";
import type { CommandAttachment } from "@/lib/nucleo/attachments";
import { liveCommands, newCommandId, onCommandInterrupted } from "@/lib/nucleo/keep";
import {
    dispatchMode,
    loadQueue,
    merged,
    moved,
    saveQueue,
    type BusyMode,
    type QueueState,
    type QueuedMessage,
} from "@/lib/nucleo/queue";
import { catalog, useText } from "@/lib/i18n";

import type { Say } from "./nucleoText";

export const QUEUE_SAY = catalog("useMessageQueue.QUEUE_SAY", {
    en: {
        steered: "Sent to the answer being written.",
        read: "Aurora read your message and takes it into account.",
        queuedInstead: "The answer had just ended: the message waits in the queue.",
        withFiles: "A message with files goes as a message of its own: it waits in the queue.",
        unread: "Aurora ended before reading your message: it goes next.",
    },
    it: {
        steered: "Inviato alla risposta in corso.",
        read: "Aurora ha letto il tuo messaggio e ne tiene conto.",
        queuedInstead: "La risposta era appena finita: il messaggio aspetta in coda.",
        withFiles: "Un messaggio con file va come messaggio a sé: aspetta in coda.",
        unread: "Aurora ha finito prima di leggere il tuo messaggio: va per primo.",
    },
});

interface Options {
    preferred: BusyMode;
    /** An answer is being written. */
    sending: boolean;
    send: (text: string, attachments: CommandAttachment[]) => void;
    say: Say;
}

type SteerStatus = Schemas["SteerReply"]["status"];

/** The command being answered last: the one a note goes to. */
function runningCommand(): string | null {
    const ids = [...liveCommands.keys()];
    return ids.length ? ids[ids.length - 1] : null;
}

export function useMessageQueue({ preferred, sending, send, say }: Options) {
    const t = useText(QUEUE_SAY);
    const [state, setState] = useState<QueueState>({ items: [], paused: false });
    const [loaded, setLoaded] = useState(false);
    // A message is on its way out of the queue: one at a time.
    const releasing = useRef(false);

    useEffect(() => {
        let alive = true;
        void loadQueue().then((found) => {
            if (!alive) return;
            // What was written before the stored queue came back goes after it.
            setState((now) => ({
                items: [...found.items, ...now.items],
                paused: found.paused || now.paused,
            }));
            setLoaded(true);
        });
        return () => {
            alive = false;
        };
    }, []);

    useEffect(() => {
        if (loaded) void saveQueue(state);
    }, [state, loaded]);

    useEffect(
        () =>
            onCommandInterrupted(() =>
                setState((now) => (now.items.length ? { ...now, paused: true } : now))
            ),
        []
    );

    // The next message goes when no answer is being written.
    useEffect(() => {
        if (!loaded || sending || state.paused || !state.items.length) {
            releasing.current = false;
            return;
        }
        if (releasing.current) return;
        releasing.current = true;
        const [first, ...rest] = state.items;
        setState({ ...state, items: rest });
        send(first.text, first.attachments);
    }, [loaded, sending, state, send]);

    const enqueue = useCallback((text: string, attachments: CommandAttachment[], front = false) => {
        const item: QueuedMessage = { id: newCommandId(), text, attachments };
        setState((now) => ({ ...now, items: front ? [item, ...now.items] : [...now.items, item] }));
    }, []);

    const steer = useCallback(async (text: string): Promise<SteerStatus> => {
        const command = runningCommand();
        if (!command) return "not_running";
        try {
            const reply = await postJson<Schemas["SteerReply"]>("/api/orchestrator/steer", {
                command_id: command,
                note_id: newCommandId(),
                text,
            });
            return reply.status;
        } catch {
            return "not_running";
        }
    }, []);

    /** Steer the running answer, or queue the message when it cannot take it. */
    const steerOrQueue = useCallback(
        async (text: string) => {
            if ((await steer(text)) === "accepted") {
                say("me", text, "text", t.steered);
            } else {
                enqueue(text, []);
                say("system", t.queuedInstead);
            }
        },
        [steer, say, enqueue, t.steered, t.queuedInstead]
    );

    /** A message from the command bar. */
    const submit = (text: string, attachments: CommandAttachment[], alternate = false) => {
        const mode = dispatchMode({
            running: sending,
            preferred,
            alternate,
            hasAttachments: attachments.length > 0,
        });
        if (mode === "now" || mode === "parallel") {
            send(text, attachments);
        } else if (mode === "steer") {
            void steerOrQueue(text);
        } else {
            if (attachments.length && (preferred === "steer") !== alternate)
                say("system", t.withFiles);
            enqueue(text, attachments);
        }
    };

    /** One queued message (without files) sent now to the running answer. */
    const steerItem = (id: string) => {
        const item = state.items.find((one) => one.id === id);
        if (!item || item.attachments.length) return;
        setState((now) => ({ ...now, items: now.items.filter((one) => one.id !== id) }));
        void steerOrQueue(item.text);
    };

    /** The notes of the steering events: read by the answer, or back to send next. */
    const steered = useCallback(
        (kind: "read" | "unread", notes: string[]) => {
            if (kind === "read") {
                say("system", t.read);
                return;
            }
            for (const text of [...notes].reverse()) enqueue(text, [], true);
            if (notes.length) say("system", t.unread);
        },
        [enqueue, say, t.read, t.unread]
    );

    const update = (change: (items: QueuedMessage[]) => QueuedMessage[]) =>
        setState((now) => ({ ...now, items: change(now.items) }));

    return {
        items: state.items,
        paused: state.paused,
        submit,
        steered,
        steerItem,
        edit: (id: string, text: string) =>
            update((items) => items.map((item) => (item.id === id ? { ...item, text } : item))),
        remove: (id: string) => update((items) => items.filter((item) => item.id !== id)),
        move: (id: string, step: -1 | 1) => update((items) => moved(items, id, step)),
        clear: () => setState({ items: [], paused: false }),
        /** Every queued message as one, sent as soon as no answer is being written. */
        sendAll: () =>
            setState((now) =>
                now.items.length > 1
                    ? { paused: false, items: [{ id: newCommandId(), ...merged(now.items) }] }
                    : { ...now, paused: false }
            ),
        pause: () => setState((now) => ({ ...now, paused: true })),
        resume: () => setState((now) => ({ ...now, paused: false })),
    };
}
