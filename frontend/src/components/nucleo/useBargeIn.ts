/**
 * @file frontend/src/components/nucleo/useBargeIn.ts
 * @description Interrupting the voice (Z6, ADR-066): while an answer is read
 * aloud and the setting is on, the page listens for the speaker talking over
 * it (bargeIn.ts). Then the answer stops and the microphone records the new
 * command, which ends by itself when the speaker stops, as after the wake
 * word. The microphone is open only while the answer is read.
 */
import { useEffect, useRef, type MutableRefObject } from "react";

import { listenForBargeIn, type BargeInListener } from "@/lib/nucleo/bargeIn";

interface Options {
    /** The setting is on and the voice is on. */
    enabled: boolean;
    /** An answer is being read aloud. */
    speaking: boolean;
    /** The answer's loudness (the sphere's meter while it plays). */
    level: MutableRefObject<() => number>;
    /** Stop the answer. */
    interrupt: () => void;
    /** Record the new command (ends by itself). */
    listen: () => void;
}

export function useBargeIn({ enabled, speaking, level, interrupt, listen }: Options) {
    const actions = useRef({ interrupt, listen });
    useEffect(() => {
        actions.current = { interrupt, listen };
    });

    useEffect(() => {
        if (!enabled || !speaking) {
            return;
        }
        let cancelled = false;
        let listener: BargeInListener | null = null;
        listenForBargeIn(
            () => level.current(),
            () => {
                if (cancelled) {
                    return;
                }
                actions.current.interrupt();
                actions.current.listen();
            }
        ).then(
            (started) => {
                if (cancelled) {
                    started.stop();
                } else {
                    listener = started;
                }
            },
            () => {
                // No microphone: the answer is simply read to the end.
            }
        );
        return () => {
            cancelled = true;
            listener?.stop();
        };
    }, [enabled, speaking, level]);
}
