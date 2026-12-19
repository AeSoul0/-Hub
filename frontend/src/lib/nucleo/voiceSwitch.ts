/**
 * @file frontend/src/lib/nucleo/voiceSwitch.ts
 * @description The Nucleo's voice switch (ADR-087), remembered in this
 * browser. Off: the same engine loop, the answers come in writing only,
 * formatted, with no microphone, wake word or spoken reply.
 */
import { readLocal, writeLocal } from "@/lib/storage";

const KEY = "aehub.nucleo.voice";

/** Whether the answers are also spoken; on unless switched off here. */
export function readVoiceOn(): boolean {
    return readLocal(KEY) !== "off";
}

export function saveVoiceOn(on: boolean): void {
    writeLocal(KEY, on ? "on" : "off");
}
