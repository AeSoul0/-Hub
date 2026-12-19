/**
 * @file frontend/src/lib/usePolling.ts
 * @description Follow background jobs without restarting the timer when callbacks change.
 */
"use client";

import { useEffect, useRef } from "react";

/** Async work can finish after the parent has supplied a new callback. */
export function useLatest<T>(value: T) {
    const ref = useRef(value);
    useEffect(() => {
        ref.current = value;
    }, [value]);
    return ref;
}

export function usePolling<T>(
    running: boolean,
    delay: number,
    read: () => Promise<T>,
    update: (next: T) => void,
    onError?: (error: unknown) => void
) {
    const latest = useLatest({ read, update, onError });
    useEffect(() => {
        if (!running) return;
        const timer = setInterval(() => {
            latest.current
                .read()
                .then((next) => latest.current.update(next))
                .catch((error) => latest.current.onError?.(error));
        }, delay);
        return () => clearInterval(timer);
    }, [running, delay, latest]);
}
