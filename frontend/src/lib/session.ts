/**
 * @file frontend/src/lib/session.ts
 * @description The session check of every page, shared by the whole tab.
 *
 * Before this, each page asked GET /api/auth/verify from scratch and showed
 * nothing but "Checking the session…" until it answered, with no limit: going
 * from the Nucleo to the Control Plane while Aurora was thinking left the
 * window on that line as long as the engine was busy loading a model.
 *
 * Now the tab remembers a session it has already seen valid: the next pages
 * open at once and check it again in the background (a session that expired
 * meanwhile still leads to the login form). The first check of a tab gives
 * up after SESSION_CHECK_TIMEOUT_MS, so the page can say so and offer Retry.
 * Only "this tab saw a valid session" is kept, in memory: never a token.
 */

import { ApiError, getJson } from "@/lib/api/client";

/** How long a session check waits for the backend before giving up. */
export const SESSION_CHECK_TIMEOUT_MS = 10_000;

export type SessionCheck = "signed-in" | "signed-out" | "unreachable" | "timeout";

// True once this tab saw a valid session, until a check says otherwise.
let known = false;

/** This tab already saw a valid session: a page may open without waiting. */
export function sessionKnown(): boolean {
    return known;
}

/** Forget the session: after a logout, a 401, or between tests. */
export function forgetSession(): void {
    known = false;
}

/** Remember a session just opened by the login form. */
export function rememberSession(): void {
    known = true;
}

/**
 * Ask the backend whether the session cookie is valid, giving up after
 * `timeoutMs`. Never throws: the answer is one of the four outcomes.
 */
export async function checkSession(
    timeoutMs: number = SESSION_CHECK_TIMEOUT_MS
): Promise<SessionCheck> {
    const controller = new AbortController();
    let timedOut = false;
    const timer = setTimeout(() => {
        timedOut = true;
        controller.abort();
    }, timeoutMs);

    try {
        await getJson("/api/auth/verify", { signal: controller.signal });
        known = true;
        return "signed-in";
    } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
            known = false;
            return "signed-out";
        }
        return timedOut ? "timeout" : "unreachable";
    } finally {
        clearTimeout(timer);
    }
}
