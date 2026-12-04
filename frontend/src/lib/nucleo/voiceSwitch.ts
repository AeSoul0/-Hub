/**
 * @file frontend/src/lib/nucleo/voiceSwitch.ts
 * @description The Nucleo's voice switch (ADR-087), remembered in this
 * browser. Off: the same engine loop, the answers come in writing only,
 * formatted, with no microphone, wake word or spoken reply.
 */

const KEY = "aehub.nucleo.voice";

/** Whether the answers are also spoken; on unless switched off here. */
export function readVoiceOn(): boolean {
    try {
        return window.localStorage.getItem(KEY) !== "off";
    } catch {
        return true;
    }
}

export function saveVoiceOn(on: boolean): void {
    try {
        window.localStorage.setItem(KEY, on ? "on" : "off");
    } catch {
        // A private window or blocked storage: the switch lasts for this page only.
    }
}
