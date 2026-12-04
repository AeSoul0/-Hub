/**
 * @file frontend/src/components/nucleo/useSmoothText.ts
 * @description A draft that grows a few characters at a time, as it is
 * written (ADR-087): the backend sends the text so far every 80 ms, and
 * this spreads each piece over the next frames instead of showing it in one
 * jump. It catches up within about eight frames, so it never falls behind
 * the model. A text that is not a continuation (a reset) shows at once, and
 * so does everything with reduced motion or without animation frames.
 */
import { useEffect, useRef, useState } from "react";

/** How much of what is left shows on each frame: an eighth, at least one character. */
const SHARE = 8;

function reducedMotion(): boolean {
    try {
        return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    } catch {
        return false;
    }
}

export function useSmoothText(target: string): string {
    const [shown, setShown] = useState(target);
    const shownRef = useRef(target);

    useEffect(() => {
        const current = shownRef.current;
        const animate =
            typeof window !== "undefined" &&
            typeof window.requestAnimationFrame === "function" &&
            !reducedMotion();
        if (!animate || !target.startsWith(current) || target.length - current.length <= 1) {
            shownRef.current = target;
            setShown(target);
            return;
        }
        let frame = 0;
        const step = () => {
            const now = shownRef.current;
            if (now.length >= target.length) {
                return;
            }
            const next = target.slice(
                0,
                now.length + Math.max(1, Math.ceil((target.length - now.length) / SHARE))
            );
            shownRef.current = next;
            setShown(next);
            frame = window.requestAnimationFrame(step);
        };
        frame = window.requestAnimationFrame(step);
        return () => window.cancelAnimationFrame(frame);
    }, [target]);

    return shown;
}
