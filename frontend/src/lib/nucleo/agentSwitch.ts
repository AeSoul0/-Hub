/**
 * @file frontend/src/lib/nucleo/agentSwitch.ts
 * @description The Nucleo's agent switch (ADR-117), remembered in this
 * browser. Off (Chat): one call to the model, and Aurora asks before using
 * the agents for a request that needs them. On: every command goes to the
 * agents (plan, tools, Critic).
 */

const KEY = "aehub.nucleo.agent";

/** Whether the commands go to the agents; off (Chat) unless switched on here. */
export function readAgentOn(): boolean {
    try {
        return window.localStorage.getItem(KEY) === "on";
    } catch {
        return false;
    }
}

export function saveAgentOn(on: boolean): void {
    try {
        window.localStorage.setItem(KEY, on ? "on" : "off");
    } catch {
        // A private window or blocked storage: the switch lasts for this page only.
    }
}

/** Ctrl+Shift+A (Cmd+Shift+A on a Mac): the switch from the keyboard. */
export function isAgentShortcut(
    event: Pick<KeyboardEvent, "key" | "ctrlKey" | "metaKey" | "shiftKey" | "altKey">
): boolean {
    return (
        (event.ctrlKey || event.metaKey) &&
        event.shiftKey &&
        !event.altKey &&
        event.key.toLowerCase() === "a"
    );
}
