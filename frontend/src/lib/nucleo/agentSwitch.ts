/**
 * @file frontend/src/lib/nucleo/agentSwitch.ts
 * @description The Nucleo's agent switch (ADR-117), remembered in this
 * browser. Off (Chat): one call to the model, and Aurora asks before using
 * the agents for a request that needs them. On: every command goes to the
 * agents (plan, tools, Critic).
 */
import { readLocal, writeLocal } from "@/lib/storage";

const KEY = "aehub.nucleo.agent";

/** Whether the commands go to the agents; off (Chat) unless switched on here. */
export function readAgentOn(): boolean {
    return readLocal(KEY) === "on";
}

export function saveAgentOn(on: boolean): void {
    writeLocal(KEY, on ? "on" : "off");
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
