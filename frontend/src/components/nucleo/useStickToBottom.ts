/**
 * @file frontend/src/components/nucleo/useStickToBottom.ts
 * @description Keep a list scrolled to its newest line: it scrolls down
 * whenever `dependency` changes.
 */
import { useEffect, useRef } from "react";

export function useStickToBottom(dependency: unknown) {
    const ref = useRef<HTMLOListElement>(null);
    useEffect(() => {
        if (ref.current) {
            ref.current.scrollTop = ref.current.scrollHeight;
        }
    }, [dependency]);
    return ref;
}
