/**
 * @file frontend/src/lib/useDocumentVisible.ts
 * @description Whether the tab is visible, kept current by the
 * "visibilitychange" event (P2, ADR-101). The polls of the shell use it to
 * wait while the tab is hidden, so a background window does not ask the
 * backend every minute for answers nobody is watching.
 */

"use client";

import { useEffect, useState } from "react";

export function useDocumentVisible(): boolean {
    const [visible, setVisible] = useState(
        () => typeof document === "undefined" || !document.hidden
    );

    useEffect(() => {
        const update = () => setVisible(!document.hidden);
        document.addEventListener("visibilitychange", update);
        return () => document.removeEventListener("visibilitychange", update);
    }, []);

    return visible;
}
