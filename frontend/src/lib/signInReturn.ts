/**
 * @file frontend/src/lib/signInReturn.ts
 * @description Coming back from a sign-in page (ChatGPT, Google, an MCP server).
 *
 * In a browser the sign-in page replaces this one and sends it back with the
 * outcome in the address. In the desktop app it opens in the system browser
 * instead (ADR-020: the app's window shows only ÆHub), so this page stays
 * where it was: once a sign-in has left, every time the window gets the focus
 * back the caller reads the state again.
 */

import { useCallback, useEffect, useRef } from "react";

export function useSignInReturn(onReturn: () => void): () => void {
    const away = useRef(false);

    useEffect(() => {
        const back = () => {
            if (away.current) {
                onReturn();
            }
        };
        window.addEventListener("focus", back);
        return () => window.removeEventListener("focus", back);
    }, [onReturn]);

    return useCallback(() => {
        away.current = true;
    }, []);
}
